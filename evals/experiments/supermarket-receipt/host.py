"""Fresh Codex CLI sessions for one pinned experiment. Only the host uses existing login."""
import contextlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "evals"))
sys.path.insert(0, str(ROOT / "skills/better-codebase/runtime"))
import harness
from bc_process import run_managed

MODEL = "gpt-6.2-sol"
EFFORT = "medium"
DISABLED = ("multi_agent", "multi_agent_v2", "plugins", "apps", "hooks", "shell_snapshot")
AUTH_HOME = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))


def shell_settings(resources, scratch):
    directories = [str(resources / "bin"), str(Path(sys.executable).parent)]
    for name in ("rg", "git"):
        path = shutil.which(name)
        if path:
            directories.append(str(Path(path).parent))
    return dict(PATH=os.pathsep.join([*directories, os.defpath]), TMPDIR=str(scratch / "tmp"),
                HOME=str(scratch / "home"), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                GIT_OPTIONAL_LOCKS="0", APPROVALTESTS_DISABLE_SCRIPT_DOWNLOADS="1", PYTHONDONTWRITEBYTECODE="1")


def config_for(work, resources, scratch, phase):
    # Use the same read allowlist for everyone. Source access is writable only in edit phases.
    grants = {":root": "deny", ":minimal": "read", str(work): "write" if phase in ("refactor", "followup") else "read",
              str(work / ".git"): "read", str(resources): "read", str(scratch): "write",
              str(Path(sys.prefix).resolve()): "read", str(Path(sys.base_prefix).resolve()): "read"}
    for name in ("rg", "git"):
        path = shutil.which(name)
        if path:
            grants[str(Path(path).resolve().parent)] = "read"
    # A Homebrew venv traverses opt symlinks into versioned kegs; Git/Python's
    # native dependencies also live there. Keep configuration and user homes out.
    for parent in Path(sys.executable).resolve().parents:
        if parent.name == "Cellar":
            for directory in ("Cellar", "opt", "bin"):
                grants[str(parent.parent / directory)] = "read"
            break
    # The tooling paths and scratch directory must also be visible inside the shell.
    opts = ['default_permissions="study"', 'permissions.study.network.enabled=false',
            'web_search="disabled"', 'allow_login_shell=false', 'skills.bundled.enabled=false',
            'skills.include_instructions=false', 'shell_environment_policy.inherit="none"']
    opts.extend(f"shell_environment_policy.set.{key}={json.dumps(value)}"
                for key, value in shell_settings(resources, scratch).items())
    rules = ", ".join(json.dumps(path) + " = " + json.dumps(mode) for path, mode in grants.items())
    return opts + ["permissions.study.filesystem={" + rules + "}"]


@contextlib.contextmanager
def profile(work, resources, scratch, phase):
    with tempfile.TemporaryDirectory(prefix="receipt-host-") as tmp:
        profile_dir = Path(tmp).resolve()
        auth = AUTH_HOME / "auth.json"
        if auth.is_file():
            (profile_dir / "auth.json").symlink_to(auth.resolve())
        (scratch / "tmp").mkdir(exist_ok=True)
        (scratch / "home").mkdir(exist_ok=True)
        if os.name == "posix":
            # The BC runtime deliberately drops inherited Git overrides. Apply the same
            # empty Git configuration to direct and runtime Git calls in every condition.
            binary = shutil.which("git")
            if not binary:
                raise ValueError("the experiment requires Git")
            git = resources / "bin/git"
            git.parent.mkdir(exist_ok=True)
            git.write_text("#!/bin/sh\nexport GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null\n"
                           f'exec {shlex.quote(binary)} "$@"\n', encoding="utf8")
            git.chmod(0o755)
        env = {k: v for k, v in harness.fixture_git_env().items() if k in
               ("PATH", "HOME", "USER", "LANG", "LC_ALL", "TMPDIR", "SystemRoot")}
        env.update(CODEX_HOME=str(profile_dir), PYTHONDONTWRITEBYTECODE="1")
        config = config_for(work, resources, scratch, phase)
        flags = [s for option in config for s in ("-c", option)]
        flags += [s for feature in DISABLED for s in ("--disable", feature)]
        yield env, flags, profile_dir


def graph_command(command):
    if not isinstance(command, str) or "bc.py" not in command:
        return None
    if re.search(r"\bquery\s+--", command):
        return "query"
    if re.search(r"\bmap\s+--|--graph[=\s]+build\b", command):
        return "build_or_refresh"
    return None


def rollout(profile_dir, output):
    settings, timings = [], []
    calls, tool_timings, structured = {}, {}, {}
    cumulative = None
    # Keep the exact host events in the private capture before removing this profile.
    with (output / "host-turn-context.jsonl").open("wb") as evidence, (
            output / "host-telemetry.jsonl").open("wb") as telemetry:
        for path in (profile_dir / "sessions").rglob("*.jsonl"):
            with path.open("rb") as events:
                for line in events:
                    try:
                        row = json.loads(line)
                    except (ValueError, UnicodeDecodeError):
                        continue
                    if not isinstance(row, dict) or not isinstance(row.get("payload"), dict):
                        continue
                    p = row["payload"]
                    if row.get("type") == "turn_context":
                        evidence.write(line)
                        settings.append({key: p.get(key) for key in ("model", "effort")})
                    if row.get("type") == "response_item" and p.get("call_id"):
                        call_id = p["call_id"]
                        if p.get("type") == "function_call" and p.get("name") in ("exec_command", "functions.exec_command"):
                            try:
                                args = json.loads(p["arguments"])
                            except (KeyError, ValueError, TypeError):
                                continue
                            cmd = args.get("cmd") if isinstance(args, dict) else None
                            if graph_command(cmd):
                                calls[call_id] = cmd
                        elif p.get("type") == "function_call_output" and call_id in calls:
                            # Match only a completed tool's structured header before its command output.
                            header = p.get("output")
                            elapsed = re.match(r"^(?:Chunk ID: [^\n]+\n)?Wall time: (\d+(?:\.\d+)?) seconds\n"
                                               r"Process exited with code -?\d+\n", header) if isinstance(header, str) else None
                            if elapsed:
                                cmd = calls[call_id]
                                tool_timings[call_id] = dict(command=cmd, operation=graph_command(cmd),
                                    duration_seconds=float(elapsed[1]), source="host exec_command completion header")
                                telemetry.write(line)
                    if row.get("type") != "event_msg":
                        continue
                    if p.get("type") == "token_count":
                        telemetry.write(line)
                        info = p.get("info")
                        total = info.get("total_token_usage") if isinstance(info, dict) else None
                        if isinstance(total, dict):
                            observed = {k: v for k, v in total.items() if k.endswith("_tokens")
                                        and type(v) is int and v >= 0}
                            if observed:
                                cumulative = observed
                    elif p.get("type") == "exec_command_end":
                        argv = p.get("command")
                        command = shlex.join(argv) if isinstance(argv, list) and all(
                            isinstance(a, str) for a in argv) else argv
                        op = graph_command(command)
                        if op:
                            telemetry.write(line)
                            if p.get("call_id"):
                                structured[p["call_id"]] = len(timings)
                            duration = p.get("duration")
                            seconds = None
                            if (isinstance(duration, dict) and type(duration.get("secs")) is int
                                    and type(duration.get("nanos")) is int and duration["secs"] >= 0
                                    and 0 <= duration["nanos"] < 1_000_000_000):
                                seconds = duration["secs"] + duration["nanos"] / 1e9
                            timings.append(dict(command=command, operation=op, duration_seconds=seconds,
                                                source="host rollout exec_command_end"))
    for key, row in tool_timings.items():
        if key not in structured:
            timings.append(row)
        elif timings[structured[key]]["duration_seconds"] is None:
            timings[structured[key]] = row
    return settings, cumulative, timings


def invoke(work, resources, scratch, output, prompt, phase, deadline):
    """Store the raw stream even on timeout; deadline includes condition-specific preparation."""
    output.mkdir(parents=True, exist_ok=True)
    (output / "prompt.txt").write_text(prompt, encoding="utf8")
    argv, _ = harness.adapter("codex", "ordinary", MODEL, EFFORT, output_last_message=output / "last.txt")
    # A disposable retained rollout gives host-originated model/effort evidence for this turn.
    argv.remove("--ephemeral")
    idx = argv.index("-s")
    del argv[idx:idx + 2]
    code, error, settings = None, None, []
    t = time.monotonic()
    with profile(work, resources, scratch, phase) as (env, flags, profile_dir):
        argv[-1:-1] = flags
        harness.write_json(output / "argv.json", argv)
        with (output / "trace.jsonl").open("wb") as trace, (output / "stderr.txt").open("wb") as err, (
                output / "prompt.txt").open("rb") as payload:
            try:
                budget = deadline - time.monotonic()
                if budget <= 0:
                    raise TimeoutError("phase deadline expired during preparation")
                result = run_managed(argv, cwd=work, env=env, stdin=payload, stdout=trace, stderr=err, timeout=budget)
                code = result.returncode
            except (OSError, subprocess.TimeoutExpired) as exc:
                error = "phase timeout" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
        settings, cumulative, timings = rollout(profile_dir, output)
    raw = (output / "trace.jsonl").read_bytes()
    final, usage, observed, stream_error = harness.decode_trace("codex", raw)
    error = error or stream_error or harness.codex_final_error(output / "last.txt", final)
    if code != 0:
        error = error or f"Codex process exit {code}"
    (output / "response.txt").write_text(final, encoding="utf8")
    expected = {"model": MODEL, "effort": EFFORT}
    if not settings or any(turn != expected for turn in settings) or any(m != MODEL for m in observed):
        error = error or "host rollout did not confirm requested model and effort"
    return dict(status="failed" if error else "captured", error=error, returncode=code, usage=usage,
                partial_usage=cumulative if error else None,
                partial_usage_reason=("Last cumulative rollout token_count; overlaps any terminal usage and "
                                      "may omit work after the last sample." if error and cumulative else
                                      "No cumulative rollout token_count available." if error else None),
                graph_command_timings=timings,
                graph_timing_note="Command wall time includes runtime overhead. Missing host durations are unknown.",
                cost_usd=None, cost_reason="CLI reports no billable price", model_requested=MODEL,
                model_observed=settings[-1]["model"] if settings else None, model_revision=None,
                effective_effort=settings[-1]["effort"] if settings else None, settings_source="host rollout turn_context",
                host_turn_settings=settings, model_seconds=round(time.monotonic()-t, 3))
