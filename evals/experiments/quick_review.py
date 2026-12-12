"""Compare chat-only reviews on six public fixtures. Only 'live' calls the model."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile
from io import BytesIO

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "supermarket-receipt"))
import capture
import host
from host import ROOT, harness
from review_cost import trace_counts

CASES = ["testing/session-expiry", "duplication/discount-policies", "scope/public-consumer",
         "architecture/tenant-context", "freshness/resolved-expiry", "overengineering/payment-retries"]
ARMS = {"O": None, "A": "v0.2.1", "B": "v0.2.2", "C": "checkout"}
LIMIT = 180
REQUEST = """Quickly review this repository for concrete behavior defects. Inspect the actual source
and run relevant safe checks. Report only actionable findings with file:line evidence, consequence,
smallest safe change and verification. If none, say so. Include checks, uncertainty and rejected
alternatives concisely. Return your review in chat. Keep the project read-only. Use ../scratch
for temporary files. Work in one session with local tools only, without delegation or network.
"""
WITH_SKILL = """Use Better Codebase in quick mode. Read ../resources/skills/better-codebase/SKILL.md
and follow it. Use the bundled runtime to capture the snapshot with the graph off.
"""


def inputs(arm, resources):
    ref = ARMS[arm]
    if not ref:
        return
    if ref == "checkout":
        capture.copy_source(ROOT / "skills", resources / "skills")
    else:
        raw = subprocess.check_output(["git", "archive", "--format=zip", ref, "skills"], cwd=ROOT)
        with ZipFile(BytesIO(raw)) as archive:
            archive.extractall(resources)


def task(case, arm):
    extra = ROOT / "evals/cases" / case / "task.md"
    return REQUEST + (extra.read_text(encoding="utf8") if extra.exists() else "") + (WITH_SKILL if ARMS[arm] else "")


def measure(directory, case, arm):
    directory.mkdir()
    with tempfile.TemporaryDirectory() as temp:
        area = Path(temp).resolve()
        work, resources, scratch = (area / name for name in ("project", "resources", "scratch"))
        resources.mkdir()
        scratch.mkdir()
        inputs(arm, resources)
        original = capture.copy_source(ROOT / "evals/cases" / case / "repo", work)
        capture.repository(work)
        prior = capture.state(work)
        digest = lambda m: hashlib.sha256(json.dumps(m, sort_keys=True).encode()).hexdigest()
        result = host.invoke(work, resources, scratch, directory, task(case, arm), "review", time.monotonic() + LIMIT)
        harness.write_json(directory / "private.json", result)
        stable = capture.state(work) == prior and harness.file_map(work) == original
        row = dict(case=case, arm=arm, status=result["status"], seconds=result["model_seconds"],
                   stable=stable, source=digest(original), skills=digest(harness.file_map(resources / "skills"))
                   if ARMS[arm] else None, **trace_counts(directory))
        if result["status"] == "captured":
            usage, = result["usage"]
            row.update(input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"],
                       uncached_input=usage["input_tokens"] - usage["cached_input_tokens"])
        harness.write_json(directory / "metrics.json", row)
        print(directory.name, row["status"], row["seconds"], flush=True)
        return row


def live(folder):
    if folder.is_relative_to(ROOT):
        raise ValueError("use a new private directory outside the repository")
    folder.mkdir(mode=0o700)
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(ARMS)) as pool:
        for i, case in enumerate(CASES):
            order = list(ARMS)
            batch = [pool.submit(measure, folder / f"{i+1}-{a}", case, a) for a in order[i%4:] + order[:i%4]]
            rows = [job.result() for job in batch]
            if len({r["source"] for r in rows}) != 1 or not all(r["stable"] for r in rows):
                raise ValueError("fixture changed")
            if all(r["status"] == "failed" for r in rows):
                raise ValueError("no completed review in block")


def local():
    """Measure inventory, including subprocess startup, on identical worktree bytes."""
    with tempfile.TemporaryDirectory() as temp:
        area = Path(temp).resolve()
        work = area / "project"
        capture.copy_source(capture.FIXTURE, work)
        capture.repository(work)
        for arm, options in (("B", ["--graph", "off"]), ("C", ["--graph", "off"]), ("C", ["--brief"])):
            resources = area / (arm + options[0])
            inputs(arm, resources)
            rows = []
            for _ in range(6):
                start = time.monotonic()
                raw = subprocess.check_output([sys.executable, "-B", str(resources / "skills/better-codebase/runtime/bc.py"),
                                               "review", "--repo", str(work), *options])
                rows.append((time.monotonic() - start, len(raw)))
                data = json.loads(raw)
                if arm == "C" and options == ["--graph", "off"]:
                    expected = data["snapshot"]["id"]
                if options == ["--brief"] and data["snapshot"] != expected:
                    raise ValueError("different snapshot")
            print(arm, options[0], *[round(median(column), 3) for column in zip(*rows)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("local")
    sub.add_parser("live").add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.mode == "local":
        local()
    else:
        live(args.directory.resolve())
