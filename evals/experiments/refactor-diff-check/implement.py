"""Run or verify one kata's fixed-review implementation blocks."""
import argparse
import datetime as dt
import importlib.util
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import protocol as study

SHARED = HERE.parent / "supermarket-receipt"
sys.path.insert(0, str(SHARED))
import capture
import host
from host import harness


def acceptance(case, source, output):
    if case == "receipt":
        return capture.acceptance(source, output, "refactor")
    if case != "diagram":
        raise ValueError(f"unknown case: {case}")
    # Import the DiagramPrinter acceptance function without calling its
    # configure(), which would replace the receipt gate in this process.
    spec = importlib.util.spec_from_file_location("diagram_fixed_review", HERE.parent / "diagram-printer/run.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.acceptance(source, output, "refactor")


def graph_off(report):
    graph = report["graph"]
    if graph["status"] != "disabled" or graph["nodes"] or graph["edges"]:
        raise ValueError("skill runtime produced graph data in the graph-off arm")


def setup_skills(arm, work, resources, scratch, out, deadline, protocol):
    dest = resources / "skills"
    for name, content in study.skill_files(arm).items():
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    if harness.fingerprint(harness.file_map(dest)) != protocol["skills"][arm]:
        raise ValueError("delivered skills differ from the frozen inventory")
    runtime = [sys.executable, "-B", str(dest / "better-codebase/runtime/bc.py")]
    with (out / "setup.txt").open("wb") as log:
        subprocess.run([*runtime, "review", "--repo", ".", "--depth", "full", "--graph", "off",
                        "--out", str(scratch)], cwd=work, env=harness.fixture_git_env(), stdout=log,
                       stderr=subprocess.STDOUT, check=True, timeout=max(0, deadline - time.monotonic()))
        graph_off(capture.read(scratch / "report.json"))
        shutil.copyfile(scratch / "report.json", resources / "prior-report.json")
        shutil.copyfile(resources / "prior-report.json", out / "initial-report.json")
        subprocess.run([*runtime, "recheck", "--repo", ".", "--report", str(resources / "prior-report.json")],
                       cwd=work, env=harness.fixture_git_env(), stdout=log, stderr=subprocess.STDOUT,
                       check=True, timeout=max(0, deadline - time.monotonic()))


def check_participant_graph(scratch, out, host_record):
    for name in ("report.json", "observations.json"):
        resource = scratch / name
        if resource.is_file() and not resource.is_symlink():
            shutil.copyfile(resource, out / name)
            if name == "report.json":
                graph_off(capture.read(resource))
    if any(event.get("operation") == "build_or_refresh" for event in host_record.get("graph_command_timings", [])):
        raise ValueError("participant trace contains a graph build or refresh")


def participant_prompt(task, review, appendix):
    common = task.read_text() + "\n\nShared review:\n\n" + review.read_text()
    return common + "\n\n" + appendix if appendix else common


def attempt(series, case, block, arm, out, protocol):
    start = time.monotonic()
    budget = protocol["deadlines_seconds"]["refactor"]
    deadline = start + budget
    task = HERE / "prompts" / f"implement-{case}.md"
    review = HERE / "reviews" / f"{case}.md"
    appendix = (HERE / "prompts/skill.md").read_text() if arm in ("B", "C") else ""
    source = protocol["source"][case]
    record = dict(case=case, block=block, arm=arm, condition=arm, phase="refactor", run_id=f"block-{block:02d}-{arm}",
                  protocol_sha256=capture.sha(series / "protocol.json"), review_sha256=capture.sha(review),
                  task_sha256=capture.sha(task), skills_sha256=protocol["skills"].get(arm),
                  budget_seconds=budget, host_version=protocol["host_version"], graph_mode="off",
                  kind="live-cli", status="failed", accepted=None, error=None, patch_replayed=False,
                  started_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    if record["review_sha256"] != protocol["reviews"][case]:
        raise ValueError("common review differs from protocol")
    (out / "common.txt").write_bytes(task.read_bytes())
    (out / "review.md").write_bytes(review.read_bytes())
    (out / "appendix.txt").write_text(appendix, encoding="utf8")
    prompt = participant_prompt(task, review, appendix)
    (out / "prompt.txt").write_text(prompt, encoding="utf8")
    with tempfile.TemporaryDirectory(prefix="fixed-review-") as name:
        area = Path(name).resolve()
        work, resources, scratch = (area / value for value in ("project", "resources", "scratch"))
        resources.mkdir()
        scratch.mkdir()
        shutil.copyfile(review, resources / "review.md")
        capture.copy_source(study.FIXTURES[case], work)
        capture.repository(work)
        baseline = capture.copy_source(work, out / "source")
        harness.write_json(out / "files.json", baseline)
        prior = capture.state(work)
        record["source_sha256"] = harness.fingerprint(baseline)
        if (source["source_sha256"] != record["source_sha256"] or source["tree"] != capture.tree(work)
                or source["commit"] != prior["head"]):
            raise ValueError("wrong initial fixture")
        try:
            if appendix:
                setup_skills(arm, work, resources, scratch, out, deadline, protocol)
            record["preparation_seconds"] = round(time.monotonic() - start, 3)
            record.update(host.invoke(work, resources, scratch, out, prompt, "refactor", deadline))
            if prior != capture.state(work):
                raise ValueError("participant changed Git HEAD, index or branch")
            if appendix:
                check_participant_graph(scratch, out, record)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            record.update(status="failed", error=str(exc))
        record["execution_seconds"] = round(time.monotonic() - start, 3)
        for name in ("trace.jsonl", "response.txt", "stderr.txt"):
            (out / name).touch(exist_ok=True)
        after, limitations = capture.after_snapshot(work, out)
    if limitations:
        record.update(status="failed", error="; ".join(limitations))
    harness.write_json(out / "after-files.json", after)
    record["after_sha256"] = harness.fingerprint(after)
    try:
        record.update(capture.patch_pair(out, create=True))
        if record["status"] == "captured":
            record["accepted"] = acceptance(case, out / "after", out)["passed"]
            if not record["accepted"]:
                record["error"] = "mandatory behavior or protected-file gate failed"
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        record.update(status="failed", accepted=None, error=str(exc))
    record["elapsed_seconds"] = round(time.monotonic() - start, 3)
    capture.seal(out, record)


def verify_run(out, protocol=None):
    """Verify an immutable flat slot against its series, before/after snapshots and exact patch."""
    out = Path(out).resolve()
    case, series = out.parent.name, out.parent.parent
    protocol = study.settings(series) if protocol is None else protocol
    match = re.fullmatch(r"block-(0[1-6])-([ABC])", out.name)
    if not match or case not in study.FIXTURES:
        raise ValueError("unexpected slot path")
    block, arm = int(match[1]), match[2]
    record = capture.read(out / "run.json")
    expected = dict(case=case, block=block, arm=arm, condition=arm, phase="refactor", run_id=out.name,
                    review_sha256=protocol["reviews"][case], task_sha256=capture.sha(HERE / "prompts" / f"implement-{case}.md"),
                    skills_sha256=protocol["skills"].get(arm), source_sha256=protocol["source"][case]["source_sha256"],
                    protocol_sha256=capture.sha(series / "protocol.json"), host_version=protocol["host_version"],
                    budget_seconds=protocol["deadlines_seconds"]["refactor"], graph_mode="off")
    if any(record.get(key) != value for key, value in expected.items()):
        raise ValueError("slot identity or frozen input mismatch")
    actual = harness.file_map(out)
    actual.pop("run.json")
    if (actual != record["artifacts"] or actual["review.md"] != expected["review_sha256"]
            or actual["common.txt"] != expected["task_sha256"]):
        raise ValueError("changed capture or delivered inputs")
    appendix = (HERE / "prompts/skill.md").read_text() if arm in ("B", "C") else ""
    if ((out / "appendix.txt").read_text() != appendix
            or (out / "prompt.txt").read_text() != participant_prompt(out / "common.txt", out / "review.md", appendix)):
        raise ValueError("participant prompt differs from assigned condition or common review")
    for name, key, inventory in (("source", "source_sha256", "files.json"), ("after", "after_sha256", "after-files.json")):
        files = harness.file_map(out / name)
        if files != capture.read(out / inventory) or harness.fingerprint(files) != record[key]:
            raise ValueError(f"{name} inventory mismatch")
    if record.get("patch_replayed"):
        pair = capture.patch_pair(out, create=False)
        if pair["before_tree"] != protocol["source"][case]["tree"] or any(record.get(key) != val for key, val in pair.items()):
            raise ValueError("patch or Git tree mismatch")
    if record["status"] == "captured":
        if (not record["patch_replayed"] or (out / "nonregular.json").exists()
                or record["model_observed"] != host.MODEL or record["effective_effort"] != host.EFFORT
                or record["accepted"] is not capture.read(out / "acceptance.json")["passed"]):
            raise ValueError("completed slot missing verified submission, settings or gate")
        if arm in ("B", "C"):
            graph_off(capture.read(out / "initial-report.json"))
    elif record["status"] != "failed" or record["accepted"] is True:
        raise ValueError("invalid failed slot")
    return record


def run(series, case):
    import fcntl  # The live runner uses POSIX advisory locks.

    protocol = study.settings(series)
    folder = series / case
    folder.mkdir(exist_ok=True)
    # Each kata has an advisory lock. Keep its inode stable
    # so a second launcher cannot bypass a running holder by unlinking the file.
    with (folder / "implement.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for block, order in enumerate(protocol["orders"][case], 1):
            for arm in order:
                dest = folder / f"block-{block:02d}-{arm}"
                if not dest.exists():
                    staging = folder / ("." + dest.name + ".running")
                    # A pre-existing staging folder identifies an interrupted attempt.
                    # Retain its raw capture and never silently repeat that model call.
                    staging.mkdir()
                    attempt(series, case, block, arm, staging, protocol)
                    staging.rename(dest)
                result = verify_run(dest, protocol)
                print(f"{case} {dest.name} {result['status']} accepted={result['accepted']}", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("series", type=Path)
    cli.add_argument("case", choices=("receipt", "diagram"))
    args = cli.parse_args()
    run(args.series.resolve(), args.case)
