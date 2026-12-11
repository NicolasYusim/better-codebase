#!/usr/bin/env python3
"""Run fixture checks and capture fresh, separately scored review sessions."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import host_antigravity
import host_vibe
from inventory import IGNORE, file_map, fingerprint
from scoring import ballot, score, compare

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CASES = HERE / "cases"
SKILLS = ROOT / "skills"
FAST = {
    "architecture/tenant-context": ["node", "--test"],
    "duplication/discount-policies": [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
    "overengineering/payment-retries": ["node", "--test", "test/payment/retry.test.ts"],
    "testing/session-expiry": [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
}
CONDITIONS = ("ordinary", "skill", "skill-graph", "native")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def run_cmd(argv, directory, **opts):
    return subprocess.run(argv, cwd=directory, text=True, capture_output=True, check=True,
                          encoding="utf8", errors="replace", **opts).stdout.strip()


def fixtures(_args):
    for case, argv in FAST.items():
        print(f"\n{case}: {' '.join(argv)}", flush=True)
        subprocess.run(argv, cwd=CASES / case / "repo", check=True,
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    return 0


def fixture_git_env():
    # Git repository/index overrides inherited from a runner must never redirect
    # operations in a disposable fixture to the contributor's actual checkout.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return {**env, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z"}


def staged_fixture(case, work):
    source = CASES / case / "repo"
    if not source.is_dir() or source.resolve().parent.parent.parent != CASES:
        raise ValueError(f"unknown case: {case}")
    inputs = file_map(source)
    shutil.copytree(source, work, ignore=IGNORE)
    # Reproducible, private base. Never attach the fixture's .git to the author's repo.
    commands = (["init", "-q", "--template="], ["add", "-f", "."],
                ["-c", "user.name=Fixture", "-c", "user.email=fixture@invalid", "commit", "-qm", "fixture base"])
    for command in commands:
        run_cmd(["git", "-c", "core.autocrlf=false", *command], work, env=fixture_git_env())
    return inputs


def fixture_tree(work):
    # Use an independent index so native review still sees exactly the proposed diff.
    env = {**fixture_git_env(), "GIT_INDEX_FILE": str((work.parent / "variant-index").resolve())}
    run_cmd(["git", "-c", "core.autocrlf=false", "add", "-f", "--all", "--", "."], work, env=env)
    return run_cmd(["git", "write-tree"], work, env=env)


def graph_for_ai(work, resources, patch):
    """Measure actual backend work on fixture bytes. A failed graph is a failed treatment."""
    sys.path.insert(0, str(SKILLS / "better-codebase" / "runtime"))
    from bc_core import snapshot
    from bc_graph import build, query
    timing = {"cold_build_seconds": None, "warm_query_seconds": None, "refresh_seconds": None}

    def measure(key, fn):
        begin = time.monotonic()
        value = fn()
        timing[key] = round(time.monotonic() - begin, 6)
        return value

    cache = resources.parent / "graph-cache"
    g = measure("cold_build_seconds", lambda: build(work, snapshot(work), cache, mode="build"))
    if patch:
        apply_patch(work, patch)
        g = measure("refresh_seconds", lambda: build(work, snapshot(work), cache, mode="refresh"))
    if g["status"] not in ("ready", "partial") or not g["nodes"] or not g.get("coverage", {}).get("extracted_inputs"):
        raise ValueError(f"graph treatment unavailable: {g.get('limitations')}")
    term = g["nodes"][0]["id"]
    measure("warm_query_seconds", lambda: query(g, "dependencies", term, limit=12))
    write_json(resources / "graph.json", g)
    return {**timing, "status": g["status"], "limitations": g.get("limitations", [])}


def apply_patch(work, patch):
    if patch.stat().st_size:
        run_cmd(["git", "apply", "--binary", "--", str(patch.resolve())], work, env=fixture_git_env())


def adapter(host, condition, model, reasoning_effort=None, *, output_last_message=None):
    if reasoning_effort is not None and host != "codex":
        raise ValueError("--reasoning-effort requires the Codex adapter")
    if host == "codex":
        flags = ["codex", "-a", "never", "exec", "--ignore-user-config", "--ignore-rules",
                 "--ephemeral", "-s", "read-only", "-m", model, "--json"]
        if reasoning_effort is not None:
            flags.extend(["-c", f"model_reasoning_effort={json.dumps(reasoning_effort)}"])
        if output_last_message is not None:
            flags.extend(["--output-last-message", str(output_last_message)])
        if condition == "native":
            flags += ["review", "--uncommitted"]
        else:
            flags.append("-")
        return flags, "read-only sandbox; normal shell search, available AST/LSP and source reads"
    if condition == "native":
        raise ValueError("native diff adapter requires Codex")
    if host != "claude":
        raise ValueError(f"unexpected built-in host {host}")
    tools = "Read,Glob,Grep,LSP"
    return (["claude", "-p", "--model", model, "--output-format", "stream-json", "--verbose",
             "--no-session-persistence", "--setting-sources", "", "--strict-mcp-config",
             "--mcp-config", '{"mcpServers":{}}', "--permission-mode", "dontAsk", "--tools", tools,
             "--allowedTools", tools], f"tools {tools}; dontAsk; no MCP servers")


def decode_codex(trace):
    # codex exec --json emits sequential turn boundaries, without a per-event turn ID.
    # Keep the last message even on errors so failed attempts retain their partial response.
    usage, models = [], []
    last_message = final = ""
    state, error = "initial", None
    thread_seen = False
    for number, line in enumerate(trace.split(b"\n" if isinstance(trace, bytes) else "\n"), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line.decode("utf8") if isinstance(line, bytes) else line)
        except (ValueError, UnicodeError):
            error = error or f"invalid Codex JSON at line {number}"
            continue
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            error = error or f"invalid Codex event at line {number}"
            continue
        kind = event["type"]
        model = event.get("model")
        if isinstance(model, str) and model not in models:
            models.append(model)
        if kind in ("turn.failed", "error"):
            reason = event.get("message") or event.get("error") or kind
            error = error or f"{kind}: {reason}"
        elif kind == "thread.started":
            if thread_seen or state != "initial":
                error = error or "additional or late Codex thread.started"
            thread_seen = True
        elif kind == "turn.started":
            if state == "active":
                error = error or "new Codex turn before previous turn.completed"
            state, final = "active", ""
        elif kind in ("item.started", "item.updated", "item.completed"):
            if state != "active":
                error = error or f"{kind} outside an active Codex turn"
            item = event.get("item")
            if not isinstance(item, dict) or not isinstance(item.get("type"), str):
                error = error or f"invalid Codex {kind} at line {number}"
            elif kind == "item.completed" and item["type"] == "agent_message":
                final = item.get("text")
                if isinstance(final, str) and final.strip():
                    last_message = final
                else:
                    final = ""
                    error = error or "empty or invalid Codex agent_message"
        elif kind == "turn.completed":
            if state != "active":
                error = error or "Codex turn.completed without an active turn"
            if not final.strip():
                error = error or "Codex turn.completed without final response"
            state = "completed"
            tokens = event.get("usage")
            if tokens is not None:
                if isinstance(tokens, dict):
                    if tokens:
                        usage.append(tokens)
                else:
                    error = error or "invalid Codex turn.completed usage"
    if state != "completed":
        error = error or "missing Codex turn.completed for the final turn"
    return last_message, usage, models, error


def codex_final_error(path, response):
    """Cross-check the CLI's own final-message output against its completed JSON turn."""
    if path.is_symlink() or not path.is_file():
        return "Codex did not write its final response"
    final = path.read_text(encoding="utf8")
    if not final.strip() or response.rstrip("\n") != final.rstrip("\n"):
        return "Codex final response missing or differs from the JSON stream"
    return None


def decode_trace(host, trace):
    if host == "codex":
        return decode_codex(trace)
    answers, usage, models = [], [], []
    error = None
    for line in trace.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        kind = record.get("type")
        if kind in ("turn.failed", "error") or record.get("is_error"):
            error = record.get("message") or record.get("error") or record.get("result") or kind
        model_name = (record.get("message") or {}).get("model") if isinstance(record.get("message"), dict) else None
        if model_name and model_name not in models:
            models.append(model_name)
        if kind == "result":
            answers.append(record.get("result", ""))
            usage.append({k: record[k] for k in ("usage", "total_cost_usd", "modelUsage", "num_turns") if k in record})
    return answers[-1] if answers else "", usage, models, error


def capture(args):
    if args.seconds < 1:
        raise ValueError("seconds must be positive")
    if args.variant != "fixture" and not args.patch:
        raise ValueError("original/reduced variants require a patch relative to the chosen fixture")
    if args.patch and args.variant == "fixture":
        raise ValueError("name the patched variant original or reduced")
    if args.condition == "native" and not args.patch:
        raise ValueError("native review requires a patch")
    effort = getattr(args, "reasoning_effort", None)
    if effort and args.host != "codex":
        raise ValueError("--reasoning-effort requires the Codex adapter")
    output = args.out.resolve()
    if any(output.is_relative_to(tree.resolve()) for tree in (CASES, SKILLS)):
        raise ValueError("use an output directory outside fixture and skill inputs")
    output.mkdir(parents=True, exist_ok=False)
    trace = output / "trace.jsonl"
    stderr = output / "stderr.txt"
    answer = output / "response.txt"
    for path in (trace, stderr, answer):
        path.touch()
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    record = {"schema": 1, "kind": "recorded" if args.recorded else "live-cli", "case": args.case,
              "condition": args.condition, "variant": args.variant, "host": args.host,
              "model_requested": args.model, "model_observed": [],
              "reasoning_effort_requested": effort, "reasoning_effort_observed": None, "host_version": None,
              "platform": platform.system() + " " + platform.release() + " " + platform.machine(),
              "python_version": platform.python_version(),
              "started_utc": now, "budget_seconds": args.seconds, "settings": "CLI defaults unless in argv",
              "isolation": "exploratory/non-blind", "status": "failed", "usage": [], "error": None}
    begin = time.monotonic()
    try:
        record["repository_revision"] = run_cmd(["git", "rev-parse", "HEAD"], ROOT, env=fixture_git_env())
        record["skills_sha256"] = fingerprint(file_map(SKILLS))
        record["harness_sha256"] = fingerprint({p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                                 for p in (Path(__file__), HERE / "scoring.py", HERE / "inventory.py", *sorted(HERE.glob("host_*.py")))})
        with tempfile.TemporaryDirectory(prefix="better-eval-") as tmp:
            work = Path(tmp) / "repo"
            resources = Path(tmp) / "resources"
            resources.mkdir()
            base_files = staged_fixture(args.case, work)
            record["base_sha256"] = fingerprint(base_files)
            prompt = (HERE / "prompt.md").read_text(encoding="utf8").strip()
            task = CASES / args.case / "task.md"
            if task.is_file():
                prompt += "\n" + task.read_text(encoding="utf8").strip()
            if args.patch:
                record["patch_sha256"] = hashlib.sha256(args.patch.read_bytes()).hexdigest()
                shutil.copyfile(args.patch, output / "input.patch")
                prompt += "\nReview the current diff against HEAD and trace its affected consumers."
            if args.condition.startswith("skill"):
                shutil.copytree(SKILLS, resources / "skills", ignore=IGNORE)
                prompt += ("\nInvoke Better Codebase. Read ../resources/skills/better-codebase/SKILL.md "
                           "and its selected resources from the supplied collection. Scope is this repository.")
            if args.condition == "skill-graph":
                record["graph"] = graph_for_ai(work, resources, args.patch)
                shutil.copyfile(resources / "graph.json", output / "graph.json")
                record["graph"]["sha256"] = hashlib.sha256((output / "graph.json").read_bytes()).hexdigest()
                prompt += "\nUse ../resources/graph.json as the local structural graph. Confirm results in code."
            else:
                if args.patch:
                    apply_patch(work, args.patch)
                if args.condition == "skill":
                    prompt += "\nGraph mode is off. Use normal source and search tools."
            if args.condition == "native":
                prompt = "Codex built-in review of --uncommitted changes (native host instructions)."
            files = file_map(work)
            if args.host == "vibe":
                prompt += "\nThe fixture contains these paths (relative to the working directory): " + json.dumps(sorted(files))
            if args.patch and args.host in ("vibe", "antigravity"):
                shutil.copyfile(args.patch, resources / "input.patch")
                prompt += "\nRead ../resources/input.patch for the proposed diff, then inspect its affected source."
            (output / "prompt.txt").write_text(prompt, encoding="utf8")
            write_json(output / "files.json", files)
            shutil.copytree(work, output / "source", ignore=IGNORE)
            if file_map(output / "source") != files:
                raise ValueError("source bytes changed during capture")
            record["source_sha256"] = fingerprint(files)
            record["source_tree"] = fixture_tree(work)
            (work.parent / "variant-index").unlink()
            if args.host == "antigravity":
                if args.condition == "native":
                    raise ValueError("native diff baseline requires Codex")
                binary, permissions, host_env = host_antigravity.prepare(
                    work, resources, args.model, args.seconds, fixture_git_env())
            elif args.host == "vibe":
                binary, permissions, host_env, settings = host_vibe.prepare(
                    work, resources, output, args.model, args.condition, args.seconds,
                    base=getattr(args, "vibe_base_url", host_vibe.DEFAULT_BASE),
                    context=getattr(args, "vibe_context", 32768), provider=getattr(args, "vibe_provider", "local"))
                record["settings"] = json.dumps(settings, sort_keys=True)
            else:
                host_env = fixture_git_env()
                binary, permissions = adapter(args.host, args.condition, args.model, effort,
                                              output_last_message=output / "host-final.txt")
            if args.host == "claude" and args.condition.startswith("skill"):
                binary += ["--add-dir", str(resources)]
            record.update({"argv": binary, "permissions": permissions, "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()})
            if args.recorded:
                shutil.copyfile(args.recorded, answer)
                record["host_version"] = "recorded input; CLI not run"
            else:
                record["host_version"] = run_cmd([binary[0], "--version"], work, timeout=10, env=host_env)
                if args.host == "vibe":
                    host_vibe.check_version(record["host_version"])
                    if getattr(args, "vibe_provider", "local") == "mistral":
                        host_vibe.authorize_provider(host_env)
                payload = host_antigravity.encode_input(prompt) if args.host == "antigravity" else prompt.encode()
                # Hosts with their own deadline need time to flush terminal events and usage.
                timeout = args.seconds + (5 if args.host in ("vibe", "antigravity") else 0)
                timeout_error = None
                with trace.open("wb") as stdout, stderr.open("wb") as err:
                    try:
                        proc = subprocess.run(binary, cwd=work, stdout=stdout, stderr=err, timeout=timeout, env=host_env,
                                              input=b"" if args.condition == "native" else payload)
                        record["returncode"] = proc.returncode
                    except subprocess.TimeoutExpired as exc:
                        timeout_error = exc
                        record["returncode"] = None
                        record["timed_out"] = True
                raw = (trace.read_bytes() if args.host == "codex" else
                       trace.read_text(encoding="utf8", errors="replace"))
                if args.host == "antigravity":
                    result, usage, models, error = host_antigravity.decode_trace(raw)
                elif args.host == "vibe":
                    result, usage, models, error = host_vibe.decode(
                        raw, output / "vibe-export", args.model, getattr(args, "vibe_provider", "local"))
                else:
                    result, usage, models, error = decode_trace(args.host, raw)
                    if args.host == "codex" and not error:
                        error = codex_final_error(output / "host-final.txt", result)
                answer.write_text(result, encoding="utf8")
                record.update({"usage": usage, "model_observed": models})
                if timeout_error is not None:
                    raise timeout_error
                if record["returncode"] or error:
                    raise ValueError(f"{args.host} exit {proc.returncode}: {error or 'see stderr.txt'}")
                if file_map(work) != files:
                    raise ValueError("host modified fixture bytes during read-only review")
            if not answer.read_text(encoding="utf8").strip():
                raise ValueError("host returned no final response; see trace")
            record["status"] = "captured"
    except (ImportError, OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        record["error"] = str(exc)
    finally:
        record["elapsed_seconds"] = round(time.monotonic() - begin, 6)
        record["response_sha256"] = hashlib.sha256(answer.read_bytes()).hexdigest()
        write_json(output / "run.json", record)
    print(f"{record['status']}: {output}" + (f" ({record['error']})" if record["error"] else ""))
    return int(record["status"] != "captured")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("fixtures", help="run all four original test suites").set_defaults(func=fixtures)
    run = subs.add_parser("run", help="capture one fresh session in a new directory")
    run.set_defaults(func=capture)
    run.add_argument("--case", required=True, choices=sorted(p.parent.relative_to(CASES).as_posix()
                                                            for p in CASES.glob("*/*/oracle.json")))
    run.add_argument("--condition", choices=CONDITIONS, required=True)
    run.add_argument("--host", choices=("codex", "claude", "vibe", "antigravity"), required=True)
    run.add_argument("--model", required=True)
    run.add_argument("--reasoning-effort", choices=("minimal", "low", "medium", "high", "xhigh", "max", "ultra"),
                     help="explicit Codex reasoning setting (subject to host/model support)")
    run.add_argument("--vibe-provider", choices=("local", "mistral"), default="local", help="Vibe inference provider")
    run.add_argument("--vibe-base-url", default=host_vibe.DEFAULT_BASE, help="local Vibe provider HTTP /v1 endpoint")
    run.add_argument("--vibe-context", type=int, default=32768, help="context length served by the local Vibe model")
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--seconds", type=int, default=120)
    run.add_argument("--recorded", type=Path, help="replay text; never classified as a live CLI run")
    run.add_argument("--variant", choices=("fixture", "original", "reduced"), default="fixture")
    run.add_argument("--patch", type=Path)
    for name, func in (("ballot", ballot), ("score", score)):
        cmd = subs.add_parser(name, help="prepare or score an independent adjudication")
        cmd.set_defaults(func=func)
        cmd.add_argument("--run", type=Path, required=True)
        cmd.add_argument("--ballot", type=Path, required=True)
        cmd.add_argument("--oracle", type=Path, help="variant-specific answer key, available only during scoring")
    cmp = subs.add_parser("compare", help="emit reproducible per-run counts and paired comparison limitations")
    cmp.set_defaults(func=compare)
    cmp.add_argument("runs", type=Path, nargs="+")
    cmp.add_argument("--diet", type=Path, help="include the Diff Diet comparison.json produced by this session")
    cmp.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        return args.func(args)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    sys.exit(main())
