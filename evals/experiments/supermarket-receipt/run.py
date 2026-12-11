#!/usr/bin/env python3
"""Run the pinned Supermarket Receipt three-condition study. Live calls require explicit subcommands."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

import capture
import host
import preflight as pre
from host import HERE, ROOT, harness

ORDERS = ["ABC", "ACB", "BAC", "BCA", "CAB", "CBA"]
BUDGET = {"review": 600, "refactor": 600, "followup": 300}
PROMPTS = HERE / "prompts"
PHASES = tuple(BUDGET)


def frozen_inputs():
    inputs = {}
    for folder in (HERE, capture.CASE, ROOT / "skills"):
        for p, value in harness.file_map(folder).items():
            inputs[(folder.relative_to(ROOT) / p).as_posix()] = value
    for p in sorted((ROOT / "evals").glob("*.py")):
        inputs[p.relative_to(ROOT).as_posix()] = capture.sha(p)
    return inputs


def freeze(out, preflight):
    if out.exists():
        raise ValueError("freeze requires a new series directory")
    record = capture.read(preflight / "preflight.json")
    if record["status"] != "passed":
        raise ValueError("successful live preflight required")
    inputs = frozen_inputs()
    out.mkdir(parents=True, mode=0o700)
    shutil.copytree(preflight, out / "preflight")
    with tempfile.TemporaryDirectory(prefix="receipt-base-") as tmp:
        work = Path(tmp) / "project"
        files = capture.copy_source(capture.FIXTURE, work)
        capture.repository(work)
        baseline = dict(source_sha256=harness.fingerprint(files), tree=capture.tree(work), commit=capture.state(work)["head"])
    protocol = dict(schema=1, series=out.name, date_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                    orders=ORDERS, deadlines_seconds=BUDGET, first_showcase_block=1, retries=0,
                    source=baseline, inputs=inputs, implementation_sha256=harness.fingerprint(inputs),
                    repository_revision=capture.git(ROOT, "rev-parse", "HEAD").decode().strip(),
                    host_version=record["host_version"], host="codex", model=host.MODEL, effort=host.EFFORT,
                    environment={"os":platform.platform(), "python":sys.version, "git":harness.run_cmd(["git", "--version"], HERE),
                                 "dependencies":harness.run_cmd([sys.executable, "-m", "pip", "freeze"], HERE).splitlines()},
                    token_and_tool_limits=None, grading="fresh independent Sol medium; rubric in prompts/grader.md",
                    partial_graph_rule="ready/partial, at least one extracted input, nonempty nodes and edges",
                    preflight_sha256=harness.fingerprint(harness.file_map(out / "preflight")))
    harness.write_json(out / "protocol.json", protocol)


def check_freeze(out):
    p = capture.read(out / "protocol.json")
    if p["inputs"] != frozen_inputs() or p["implementation_sha256"] != harness.fingerprint(p["inputs"]):
        raise ValueError("implementation or experiment changed after freeze")
    if p["host_version"] != harness.run_cmd(["codex", "--version"], HERE):
        raise ValueError("Codex version changed since preflight")
    if p["preflight_sha256"] != harness.fingerprint(harness.file_map(out / "preflight")):
        raise ValueError("preflight was modified")
    if p["orders"] != ORDERS or p["deadlines_seconds"] != BUDGET or p["model"] != host.MODEL or p["effort"] != host.EFFORT:
        raise ValueError("protocol does not match runner")
    env = p["environment"]
    if env["python"] != sys.version or env["os"] != platform.platform() or sorted(env["dependencies"]) != sorted(
            harness.run_cmd([sys.executable, "-m", "pip", "freeze"], HERE).splitlines()):
        raise ValueError("Python environment changed after freeze")
    return p


def graph_actions(output):
    actions = []
    for line in (output / "trace.jsonl").read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        item = event.get("item") or {}
        if event.get("type") != "item.completed" or item.get("type") != "command_execution":
            continue
        cmd = item.get("command", "")
        if re.search(r"\bquery\b|recheck|--observations|graph-cache\.json|report\.json", cmd):
            # A general report read may concern observations alone. Preserve the command for inspection.
            if re.search(r"bc\.py[\x27\x22]?\s+query\b", cmd):
                kind = "runtime_query"
            elif re.search(r"graph-cache\.json|\[.graph.\]|\.graph\b", cmd):
                kind = "graph_reference"
            else:
                kind = "report_or_workflow"
            actions.append(dict(kind=kind, command=cmd, exit=item.get("exit_code"),
                                duration_ms=item.get("duration_ms")))
    return actions


def treatment(condition, phase, work, resources, scratch, output, deadline):
    if condition == "A" or phase == "followup":
        return (PROMPTS / "A.md").read_text() if phase != "followup" else "", None
    shutil.copytree(harness.SKILLS, resources / "skills", ignore=harness.IGNORE)
    mode = "build" if condition == "C" else "off"
    prefix = "python -B ../resources/skills/better-codebase/runtime/bc.py"
    command = f"review --repo . --depth full --graph {mode} --out ../scratch"
    t = time.monotonic()
    subprocess.run([sys.executable, "-B", str(resources / "skills/better-codebase/runtime/bc.py"), *command.split()],
                   cwd=work, capture_output=True, timeout=max(0, deadline - time.monotonic()), check=True)
    report = capture.read(scratch / "report.json")
    g = report["graph"]
    harness.write_json(output / "initial-graph.json", g)
    metric = dict(mode=mode, status=g["status"], coverage=g.get("coverage"), limitations=g["limitations"],
                  cold_build_seconds=g.get("metrics", {}).get("seconds") if mode == "build" else None,
                  preparation_seconds=round(time.monotonic() - t, 3), query_seconds=None, refresh_seconds=None)
    if condition == "C":
        if g["status"] not in ("ready", "partial") or not g["nodes"] or not g["edges"] or not g["coverage"]["extracted_inputs"]:
            raise ValueError(f"graph treatment unavailable: {g['status']} {g['limitations']}")
        t = time.monotonic()
        query = [sys.executable, "-B", str(resources / "skills/better-codebase/runtime/bc.py"), "query",
                 "--report", str(scratch / "report.json"), "--operation", "dependencies", "--term", "ShoppingCart"]
        with (output / "setup-query.json").open("wb") as log:
            subprocess.run(query,cwd=work, stdout=log, stderr=subprocess.PIPE, check=True, timeout=max(0, deadline - time.monotonic()))
        metric["query_seconds"] = round(time.monotonic() - t, 3)
    appendix = ((PROMPTS / "skill.md").read_text() + (PROMPTS / f"{condition}.md").read_text()
                + f"\n{prefix} {command} --observations ../scratch/observations.json\n"
                + f"{prefix} recheck --repo . --report ../scratch/report.json\n")
    return appendix, metric


def phase_run(out, area, phase, condition, source, review):
    t = time.monotonic()
    deadline = t + BUDGET[phase]
    out.mkdir()
    work = area / "project"
    if not work.exists():
        capture.copy_source(source, work)
        capture.repository(work)
    scratch = area / "scratch"
    resources = area / "resources"
    for p in (scratch, resources):
        p.mkdir(exist_ok=True)
    baseline = capture.copy_source(work, out / "source")
    harness.write_json(out / "files.json", baseline)
    prior = capture.state(work)
    p = capture.read(out.parents[1] / "protocol.json")
    rec = dict(phase=phase, condition=condition, run_id=out.parent.name, protocol_sha256=capture.sha(out.parents[1] / "protocol.json"),
               kind="live-cli", status="failed", error=None, source_sha256=harness.fingerprint(baseline),
               host_version=p["host_version"], budget_seconds=BUDGET[phase], accepted=None, graph=None, usage=[],
               cost_usd=None, model_seconds=None, started_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    try:
        if phase != "followup" and rec["source_sha256"] != p["source"]["source_sha256"]:
            raise ValueError("initial fixture mismatch")
        appendix, rec["graph"] = treatment(condition, phase, work, resources, scratch, out, deadline)
        common = (PROMPTS / f"{phase}.md").read_text() + "\n" + (PROMPTS / "common.md").read_text()
        (out / "common.txt").write_text(common)
        (out / "appendix.txt").write_text(appendix)
        prompt = common + "\n" + appendix
        if phase == "refactor":
            prompt += "\nYour completed review follows.\n\n" + (review / "response.txt").read_text()
            rec["review_response_sha256"] = capture.sha(review / "response.txt")
            if condition != "A":
                shutil.copyfile(review / "evidence/report.json", resources / "prior-report.json")
                prompt += "\nUse ../resources/prior-report.json for the pre-edit recheck."
        rec.update(host.invoke(work, resources, scratch, out, prompt, phase, deadline))
        if rec["graph"]:
            rec["graph"]["participant_commands"] = graph_actions(out)
            evidence = out / "evidence"
            evidence.mkdir()
            for name in ("report.json", "report.md", "report.html", "observations.json"):
                if (scratch / name).is_file() and not (scratch / name).is_symlink():
                    shutil.copyfile(scratch / name, evidence / name)
        if phase == "review" and capture.state(work) != prior:
            rec.update(status="failed", error="participant modified Git HEAD, index or branch")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        rec.update(status="failed", error=str(exc))
    rec["execution_seconds"] = round(time.monotonic() - t, 3)
    for name in ("trace.jsonl", "response.txt", "stderr.txt"):
        (out / name).touch(exist_ok=True)
    after, limitations = capture.after_snapshot(work, out)
    if limitations:
        rec.update(status="failed", error="; ".join(limitations))
    harness.write_json(out / "after-files.json", after)
    rec["after_sha256"] = harness.fingerprint(after)
    try:
        rec.update(capture.patch_pair(out, create=True))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        rec.update(status="failed", patch_replayed=False, error=f"patch replay: {exc}")
    if phase == "review" and rec.get("patch_replayed") and rec["before_tree"] != rec["after_tree"]:
        rec.update(status="failed", error="read-only fixture changed")
    if rec["status"] == "captured":
        try:
            rec["accepted"] = True if phase == "review" else capture.acceptance(out / "after", out, phase)["passed"]
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            rec.update(status="failed", error=f"acceptance unavailable: {exc}")
        if rec["accepted"] is False:
            rec["error"] = "mandatory behavior or protected-file gate failed"
    rec["elapsed_seconds"] = round(time.monotonic() - t, 3)
    capture.seal(out, rec)
    return capture.verify(out)


def trajectory(out, name, condition):
    folder = out / name
    folder.mkdir()
    with tempfile.TemporaryDirectory(prefix="receipt-work-") as temp:
        area = Path(temp).resolve()
        reason = None
        for phase in PHASES:
            dest = folder / phase
            if reason:
                dest.mkdir()
                capture.seal(dest, dict(phase=phase, condition=condition, run_id=name, status="skipped", error=reason,
                                        accepted=None, usage=[], model_seconds=None, elapsed_seconds=None, cost_usd=None,
                                        protocol_sha256=capture.sha(out / "protocol.json")))
                continue
            if phase == "followup":
                # Use only the frozen after source in a fresh anonymous repo/profile.
                active = area / "neutral"
                active.mkdir()
                source = folder / "refactor/after"
            else:
                active = area
                source = capture.FIXTURE
                if phase == "refactor":
                    for d in ("scratch", "resources"):
                        shutil.rmtree(area / d)
            result = phase_run(dest, active, phase, condition, source, folder / "review")
            if result["status"] != "captured" or not result["accepted"]:
                reason = f"{phase}: {result['error'] or result['status']}"
            print(f"{name} {phase}: {result['status']} accepted={result['accepted']} {result['error'] or ''}",flush=True)


def live(out):
    check_freeze(out)
    # Single process per series; no phase is silently repeated across interruptions.
    lock = out / "active.lock"
    with lock.open("x") as token:
        token.write(str(os.getpid()))
    try:
        for number, order in enumerate(ORDERS, 1):
            for condition in order:
                name = f"block-{number:02}-{condition}"
                folder = out / name
                if folder.exists():
                    for phase in PHASES:
                        if not (folder / phase / "run.json").is_file():
                            raise ValueError(f"interrupted trajectory {name}; preserve it before starting another series")
                        capture.verify(folder / phase)
                else:
                    trajectory(out, name, condition)
    finally:
        lock.unlink()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="cmd", required=True)
    for cmd, help_text in [("preflight","probe sandbox and run a neutral live graph-off review"),
                           ("freeze","bind sources, checks, prompts and host to a new series"),
                           ("live","run all 18 trajectories sequentially, without retries"),
                           ("acceptance","run independent and public behavior checks"),
                           ("verify","recompute all saved snapshot, artifact and patch identities"),
                           ("grade","grade completed submissions in separate fresh model sessions"),
                           ("publish","build a redacted local copy of the study summary and raw data index"),
                           ("aggregate","regenerate the integrity-checked JSON and Markdown results")]:
        parser = sub.add_parser(cmd, help=help_text)
        parser.add_argument("--out",type=Path, required=True)
        if cmd == "publish":
            parser.add_argument("--dest",type=Path, required=True)
        if cmd == "freeze":
            parser.add_argument("--preflight",type=Path, required=True)
        if cmd == "acceptance":
            parser.add_argument("--source",type=Path, default=capture.FIXTURE)
            parser.add_argument("--html",action="store_true")
    a = cli.parse_args()
    out = a.out.resolve()
    if a.cmd == "preflight":
        pre.preflight(out)
    elif a.cmd == "freeze":
        freeze(out, a.preflight.resolve())
    elif a.cmd == "live":
        live(out)
    elif a.cmd == "acceptance":
        out.mkdir(parents=True,exist_ok=False)
        return int(not capture.acceptance(a.source.resolve(), out, "followup" if a.html else "refactor")["passed"])
    elif a.cmd == "verify":
        check_freeze(out)
        for path in sorted(out.glob("block-*/*/run.json")):
            capture.verify(path.parent)
            print(path.parent.relative_to(out))
    else:
        import reporting
        if a.cmd == "publish":
            return reporting.publish(out, a.dest.resolve())
        else:
            return getattr(reporting, a.cmd)(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
