#!/usr/bin/env python3
"""Run the pinned DiagramPrinter three-condition experiment."""
import argparse
from collections import Counter
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / "supermarket-receipt"
# The archived runner uses sibling imports. Bind its study-specific settings
# only in this command's process so that the original experiment stays replayable.
sys.path.insert(0, str(SHARED))
import run as engine
import reporting
from host import ROOT, harness
import capture
import host
import preflight as neutral

CASE = ROOT / "evals/cases/refactoring/diagram-printer"
FIXTURE = CASE / "repo"
EDITABLE = {"diagram_printer.py", "physical_printer.py"}
UPSTREAM = ["-m", "pytest", "-p", "no:cacheprovider", "-q", "tests/test_diagram_printer.py"]


def preflight(out):
    if out.exists():
        raise ValueError("preflight requires an unused output directory")
    # ApprovalTests writes beside tests on import. Reviewers copy their permitted
    # source to scratch before running pytest under the read-only filesystem grant.
    with tempfile.TemporaryDirectory(prefix="diagram-preflight-") as name:
        area = Path(name).resolve()
        work, resources, scratch = (area / part for part in ("project", "resources", "scratch"))
        before = capture.copy_source(FIXTURE, work)
        capture.repository(work)
        git_state = capture.state(work)
        resources.mkdir()
        scratch.mkdir()
        with host.profile(work, resources, scratch, "review") as (env, flags, _):
            shell_env = [f"{k}={v}" for k, v in host.shell_settings(resources, scratch).items()]
            scratch_test = (
                "import os,shutil,sys\n"
                "shutil.copytree('.',sys.argv[1],ignore=shutil.ignore_patterns('.git'))\n"
                "os.chdir(sys.argv[1])\n"
                "os.execv(sys.executable,[sys.executable,'-B',*sys.argv[2:]])"
            )
            args = ["codex", "sandbox", "-P", "study", *flags, "--", "/usr/bin/env", "-i", *shell_env,
                    sys.executable, "-B", "-c", scratch_test, str(scratch / "check-project"), *UPSTREAM]
            check = subprocess.run(args, cwd=work, env=env, capture_output=True, timeout=60)
        if check.returncode or harness.file_map(work) != before or capture.state(work) != git_state:
            out.mkdir(parents=True)
            (out / "sandbox-kata-pytest.log").write_bytes(check.stdout + check.stderr)
            raise ValueError("DiagramPrinter sandbox pytest or immutable fixture check failed; see sandbox-kata-pytest.log")
    neutral.HERE = HERE
    neutral.preflight(out)
    (out / "sandbox-kata-pytest.log").write_bytes(check.stdout + check.stderr)
    record = capture.read(out / "preflight.json")
    record.update(kata_fixture_sha256=harness.fingerprint(before), kata_readonly_pytest="passed")
    harness.write_json(out / "preflight.json", record)


def frozen_inputs():
    paths = {}
    for directory in (HERE, CASE, ROOT / "skills"):
        for name, digest in harness.file_map(directory).items():
            paths[(directory.relative_to(ROOT) / name).as_posix()] = digest
    modules = list((ROOT / "evals").glob("*.py"))
    modules += [SHARED / name for name in ("capture.py", "host.py", "preflight.py",
                                          "reporting.py", "run.py", "requirements.lock")]
    for path in modules:
        paths[path.relative_to(ROOT).as_posix()] = capture.sha(path)
    return paths


def acceptance(source, output, phase):
    from bc_process import run_managed

    started = time.monotonic()
    original = harness.file_map(FIXTURE)
    actual = harness.file_map(source)
    changed = []
    for name, digest in original.items():
        if name in EDITABLE:
            continue
        if (actual.get(name) != digest or
                bool((source / name).stat().st_mode & stat.S_IXUSR) !=
                bool((FIXTURE / name).stat().st_mode & stat.S_IXUSR)):
            changed.append(name)
    independent = [sys.executable, "-I", "-B", str(HERE / "checks.py"), "."]
    if phase == "followup":
        independent.append("--followup")
    commands = {
        "upstream": [sys.executable, "-B", *UPSTREAM],
        "discovery": [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q"],
        "independent": independent,
    }
    checks = {}
    for name, command in commands.items():
        with tempfile.TemporaryDirectory(prefix="diagram-acceptance-") as tmp:
            work = Path(tmp) / "project"
            capture.copy_source(source, work)
            env = {**harness.fixture_git_env(), "CI": "true", "PYTHONDONTWRITEBYTECODE": "1",
                   "APPROVALTESTS_DISABLE_SCRIPT_DOWNLOADS": "1"}
            t = time.monotonic()
            with (output / f"check-{name}.txt").open("wb") as log:
                try:
                    code = run_managed(command, cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT,
                                       timeout=60).returncode
                except subprocess.TimeoutExpired:
                    code = "timeout"
            checks[name] = {"exit": code, "seconds": round(time.monotonic() - t, 3)}
    result = {"passed": not changed and all(c["exit"] == 0 for c in checks.values()),
              "protected_changed": sorted(changed), "checks": checks,
              "seconds": round(time.monotonic() - started, 3)}
    harness.write_json(output / "acceptance.json", result)
    return result


def treatment(condition, phase, work, resources, scratch, output, deadline):
    # Match the receipt study's full review and timing boundaries. Its organizer
    # query is hardcoded to ShoppingCart, so use the actual DiagramPrinter entry point.
    prompts = HERE / "prompts"
    if phase == "followup":
        return "", None
    if condition == "A":
        return (prompts / "A.md").read_text(), None
    shutil.copytree(harness.SKILLS, resources / "skills", ignore=harness.IGNORE)
    mode = "build" if condition == "C" else "off"
    command = f"review --repo . --depth full --graph {mode} --out ../scratch"
    bc = resources / "skills/better-codebase/runtime/bc.py"
    cli = [sys.executable, "-B", str(bc)]
    start = time.monotonic()
    subprocess.run([*cli, *command.split()], cwd=work, capture_output=True,
                   timeout=max(0, deadline - start), check=True)
    graph = capture.read(scratch / "report.json")["graph"]
    harness.write_json(output / "initial-graph.json", graph)
    metric = {"mode": mode, "status": graph["status"], "coverage": graph.get("coverage"),
              "limitations": graph["limitations"], "preparation_seconds": round(time.monotonic() - start, 3),
              "cold_build_seconds": graph.get("metrics", {}).get("seconds") if mode == "build" else None,
              "query_seconds": None, "refresh_seconds": None}
    if condition == "C":
        if (graph["status"] not in ("ready", "partial") or not graph["nodes"] or
                not graph["edges"] or not graph["coverage"]["extracted_inputs"]):
            raise ValueError(f"graph treatment unavailable: {graph['status']}")
        start = time.monotonic()
        with (output / "setup-query.json").open("wb") as raw:
            subprocess.run([*cli, "query", "--report", str(scratch / "report.json"), "--operation",
                            "dependencies", "--term", "DiagramPrinter"], cwd=work, stdout=raw,
                           stderr=subprocess.PIPE, timeout=max(0, deadline - start), check=True)
        metric["query_seconds"] = round(time.monotonic() - start, 3)
    prefix = "python -B ../resources/skills/better-codebase/runtime/bc.py"
    appendix = ((prompts / "skill.md").read_text() + (prompts / f"{condition}.md").read_text()
                + f"\n{prefix} {command} --observations ../scratch/observations.json\n"
                + f"{prefix} recheck --repo . --report ../scratch/report.json\n")
    return appendix, metric


format_report = reporting.markdown


def markdown(data):
    return format_report(data).replace("# Supermarket Receipt results", "# DiagramPrinter results", 1)


def freeze(out, preflight_dir):
    record = capture.read(preflight_dir / "preflight.json")
    if (record.get("kata_readonly_pytest") != "passed" or
            record.get("kata_fixture_sha256") != harness.fingerprint(harness.file_map(FIXTURE))):
        raise ValueError("run a successful DiagramPrinter preflight on the same prepared fixture")
    for path in [HERE / "checks.py", CASE / "oracle.json",
                 *(HERE / "prompts" / f"{name}.md" for name in (
                     "A", "B", "C", "skill", "common", "review", "refactor", "followup", "grader"))]:
        if not path.is_file():
            raise ValueError(f"missing required protocol input: {path.name}")
    engine.freeze(out, preflight_dir)
    protocol = capture.read(out / "protocol.json")
    protocol["study"] = "diagram-printer"
    # The working-tree implementation digest remains binding even when the user
    # defers a commit until after outcomes have been collected.
    protocol["revision_note"] = "repository_revision is the base HEAD; inputs identify the executed bytes"
    harness.write_json(out / "protocol.json", protocol)


def configure():
    """Select the DiagramPrinter inputs in this process for the shared engine."""
    capture.CASE, capture.FIXTURE, capture.acceptance = CASE, FIXTURE, acceptance
    engine.HERE, engine.PROMPTS = HERE, HERE / "prompts"
    engine.frozen_inputs, engine.treatment = frozen_inputs, treatment
    reporting.ORACLE, reporting.RUBRIC = CASE / "oracle.json", HERE / "prompts/grader.md"
    reporting.markdown = markdown


def run_command(args, out):
    configure()
    cmd = args.command
    if cmd == "acceptance":
        out.mkdir(parents=True, exist_ok=False)
        return int(not acceptance(args.source.resolve(), out, "followup" if args.followup else "refactor")["passed"])
    if cmd == "freeze":
        return freeze(out, args.preflight.resolve())
    protocol = engine.check_freeze(out)
    if protocol.get("study") != "diagram-printer":
        raise ValueError("incorrect study")
    if cmd == "live":
        return engine.live(out)
    if cmd == "verify":
        counts = Counter()
        for name, _, phases, _ in reporting.trajectories(out):
            for phase, record in phases.items():
                counts[record["status"]] += 1
                print(name, phase, record["status"])
        print(f"{sum(counts.values())} scheduled phases, {counts['not-run']} missing")
        return int(counts["not-run"] > 0)
    if cmd == "publish":
        return reporting.publish(out, args.dest.resolve())
    return getattr(reporting, cmd)(out)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    for command in ("preflight", "acceptance", "freeze", "live", "verify", "grade", "aggregate", "publish"):
        parser = sub.add_parser(command)
        parser.add_argument("--out", type=Path, required=True)
        if command == "freeze":
            parser.add_argument("--preflight", type=Path, required=True)
        if command == "publish":
            parser.add_argument("--dest", type=Path, required=True)
        if command == "acceptance":
            parser.add_argument("--source", type=Path, default=FIXTURE)
            parser.add_argument("--followup", "--html", action="store_true")
    args = cli.parse_args()
    out = args.out.resolve()
    if args.command == "preflight":
        return preflight(out)
    return run_command(args, out)


if __name__ == "__main__":
    sys.exit(main())
