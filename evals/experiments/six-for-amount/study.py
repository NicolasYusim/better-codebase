"""Replay the shared-review receipt trees and measure a neutral business-rule change."""
import argparse
import concurrent.futures
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
FIRST = HERE.parent / "supermarket-receipt"
sys.path.insert(0, str(FIRST))
import capture
import host
from host import ROOT, harness, run_managed

DATA = ROOT / "evals/results/refactor-diff-check/data"
BASE = "1bb98c9dbfd51156e303a6c4a105da78f0096db0"
ORDERS = ("OABC", "ABCO", "BCOA", "COAB", "CBAO", "OBAC")
LIMIT = 300


def plan():
    records = capture.read(DATA / "runs.json")["receipt"]
    slots = {}
    for block, order in enumerate(ORDERS, 1):
        for arm in order:
            key = f"block-{block:02d}-{arm}"
            slot = dict(tree=BASE, patch=None)
            if arm != "O":
                item = records[key]
                patch = DATA / "patches/receipt" / (key + ".patch")
                if not (item["accepted"] and item["patch_replayed"] and item["before_tree"] == BASE
                        and item["patch_sha256"] == capture.sha(patch)):
                    raise ValueError(f"unverified starting patch for {key}")
                slot.update(tree=item["after_tree"], patch=item["patch_sha256"])
            slots[key] = slot
    inputs = [HERE / name for name in ("study.py", "task.md", "gate.py")]
    inputs += [FIRST / name for name in ("host.py", "capture.py", "checks.py", "prompts/common.md",
                                         "requirements.lock")]
    inputs += [ROOT / "evals/harness.py", ROOT / "evals/inventory.py",
               ROOT / "skills/better-codebase/runtime/bc_process.py", DATA / "runs.json"]
    return dict(model=host.MODEL, effort=host.EFFORT, seconds=LIMIT, slots=slots,
                hashes={str(p.relative_to(ROOT).as_posix()): capture.sha(p) for p in inputs})


def prepare(key, slot, project):
    capture.copy_source(capture.FIXTURE, project)
    capture.repository(project)
    if capture.tree(project) != BASE:
        raise ValueError("prepared fixture has changed")
    if slot["patch"]:
        patch = DATA / "patches/receipt" / (key + ".patch")
        if capture.sha(patch) != slot["patch"]:
            raise ValueError("starting patch changed")
        capture.git(project, "apply", "--index", "--binary", "--", str(patch))
    if capture.tree(project) != slot["tree"]:
        raise ValueError(f"tree mismatch for {key}")


def rule_check(project, out):
    with tempfile.TemporaryDirectory() as tmp, (out / "check-six.txt").open("wb") as log:
        fresh = Path(tmp) / "project"
        capture.copy_source(project, fresh)
        try:
            return run_managed([sys.executable, "-I", "-B", str(HERE / "gate.py")], cwd=fresh,
                               stdout=log, stderr=subprocess.STDOUT, env=harness.fixture_git_env(),
                               timeout=60).returncode
        except subprocess.TimeoutExpired:
            return "timeout"


def validate_inputs(series):
    series.mkdir(mode=0o700)
    protocol = plan()
    for key, slot in protocol["slots"].items():
        directory = series / key
        directory.mkdir()
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            prepare(key, slot, project)
            capture.copy_source(project, directory / "source")
            if not capture.acceptance(project, directory, "refactor")["passed"]:
                raise ValueError(f"existing behavior failed before {key}")
            if rule_check(project, directory) != 1:
                raise ValueError(f"expected missing six-item rule before {key}")
    harness.write_json(series / "protocol.json", protocol)
    print(f"Verified {len(protocol['slots'])} starting trees and baseline gates.")


def measure(directory, slot):
    out = directory / "submission"
    out.mkdir()
    capture.copy_source(directory / "source", out / "source")
    with tempfile.TemporaryDirectory() as tmp:
        area = Path(tmp).resolve()
        work = area / "project"
        capture.copy_source(out / "source", work)
        capture.repository(work)
        if capture.tree(work) != slot["tree"]:
            raise ValueError("starting tree drift")
        before = capture.state(work)
        for name in ("resources", "scratch"):
            (area / name).mkdir()
        prompt = "\n".join(p.read_text(encoding="utf8") for p in (HERE / "task.md", FIRST / "prompts/common.md"))
        record = host.invoke(work, area / "resources", area / "scratch", out, prompt,
                             "followup", time.monotonic() + LIMIT)
        _, limitations = capture.after_snapshot(work, out)
        record["stable"] = not limitations and before == capture.state(work)
    record.update(capture.patch_pair(out, create=True))
    harness.write_json(out / "result.json", record)
    print(directory.name, record["status"], flush=True)
    return record["status"]


def score(directory, slot):
    out = directory / "submission"
    record = capture.read(out / "result.json")
    replay = capture.patch_pair(out, create=False)
    if slot["tree"] != replay["before_tree"] or any(record[k] != v for k, v in replay.items()):
        raise ValueError("recorded patch or tree changed")
    after = out / "after"
    gates = capture.acceptance(after, out, "refactor")
    new_rule = rule_check(after, out)
    original_tests = harness.file_map(out / "source" / "tests")
    current_tests = harness.file_map(after / "tests") if (after / "tests").is_dir() else {}
    protected = all(current_tests.get(k) == v for k, v in original_tests.items())
    stats = capture.git(after, "apply", "--numstat", "-z", "--", str(out / "change.patch")) if (
        out / "change.patch").stat().st_size else b""
    changes = [s.split(b"\t", 2) for s in stats.split(b"\0") if s]
    counts = [n for added, removed, _ in changes for n in (added, removed)]
    passed = (record["status"] == "captured" and record["stable"] and gates["passed"]
              and protected and new_rule == 0 and bool(changes))
    usage = record["usage"]
    return dict(slot=directory.name, status=record["status"], passed=passed, seconds=record["model_seconds"],
                files=len(changes), lines=sum(map(int, counts)) if all(n.isdigit() for n in counts) else None,
                checks={k: c["exit"] for k, c in gates["checks"].items()}, six=new_rule,
                protected=protected and not gates["protected_changed"], patch_sha256=replay["patch_sha256"],
                **{k: sum(u[k] for u in usage) if usage and all(k in u for u in usage) else None
                   for k in ("input_tokens", "cached_input_tokens", "output_tokens")})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "live", "score"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    series = args.directory.resolve()
    if series.is_relative_to(ROOT):
        parser.error("use a new private directory outside the checkout")
    if args.command == "prepare":
        return validate_inputs(series)
    protocol = plan()
    if protocol != capture.read(series / "protocol.json"):
        parser.error("study inputs changed")
    slots = protocol["slots"]
    if args.command == "live":
        # Do not rerun a slot, even if a previous attempt was interrupted.
        (series / "started").touch(exist_ok=False)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            for block in range(1, 7):
                batch = [pool.submit(measure, series / key, slot) for key, slot in slots.items()
                         if key.startswith(f"block-{block:02d}-")]
                if [job.result() for job in batch] == ["failed"] * 4:
                    raise SystemExit("all sessions failed in a block, stopping")
    else:
        summary = [score(series / key, slot) if (series / key / "submission/result.json").exists()
                   else dict(slot=key, status="missing", passed=False) for key, slot in slots.items()]
        harness.write_json(series / "summary.json", summary)
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
