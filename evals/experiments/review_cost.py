"""Separate recorded agent usage from local report overhead. Never print trace text."""
import argparse
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "supermarket-receipt"))
import capture
from host import ROOT

RESULTS = ROOT / "evals/results/0.2.1-supermarket-receipt-review-600/data/runs"


def medians(rows):
    return {key: round(median(r[key] for r in rows), 3) for key in rows[0]}


def trace_counts(directory):
    commands = []
    output = 0
    with (directory / "trace.jsonl").open(encoding="utf8") as trace:
        for line in trace:
            event = json.loads(line)
            item = event.get("item") or {}
            if event.get("type") == "item.completed" and item.get("type") == "command_execution":
                commands.append(item["command"])
                output += len(item["aggregated_output"].encode())
    return dict(completed_commands=len(commands), repeated_commands=len(commands) - len(set(commands)),
                command_output_bytes=output, answer_bytes=(directory / "response.txt").stat().st_size)


def recorded(arm, private=None):
    rows = []
    for block in range(1, 7):
        key = f"block-{block:02d}-{arm}"
        record = capture.read(RESULTS / (key + ".json"))
        review = record["phases"]["review"]
        if record["id"] != key or review["status"] != "captured":
            raise ValueError("expected the complete ten-minute series")
        usage, = review["usage"]
        rows.append(dict(seconds=review["elapsed_seconds"], input_tokens=usage["input_tokens"],
                         uncached_input=usage["input_tokens"] - usage["cached_input_tokens"],
                         output_tokens=usage["output_tokens"]))
        if private:
            directory = private / key / "review"
            sealed = capture.verify(directory)
            if sealed["usage"] != review["usage"] or sealed["source_sha256"] != review["source_sha256"]:
                raise ValueError("private capture differs from published run")
            rows[-1].update(trace_counts(directory))
    return medians(rows)


def local():
    rows = {"build": [], "auto": []}
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        work = root / "project"
        capture.copy_source(capture.FIXTURE, work)
        capture.repository(work)
        for block in range(6):
            out = root / str(block)
            for mode in rows:
                start = time.monotonic()
                raw = subprocess.check_output([sys.executable, "-B", "skills/better-codebase/runtime/bc.py",
                    "review", "--depth", "full", "--repo", str(work), "--graph", mode, "--out", str(out)], cwd=ROOT)
                elapsed = time.monotonic() - start
                summary = json.loads(raw)
                full = (out / "report.json").read_bytes()
                report = json.loads(full)
                graph = report["graph"]
                if graph["metrics"]["mode"] != {"build": "full rebuild", "auto": "cache"}[mode]:
                    raise ValueError("expected a cold build followed by a cache hit")
                if mode == "build":
                    first = graph
                elif graph["graph_id"] != first["graph_id"] or graph["edges"] != first["edges"] or graph["nodes"] != first["nodes"]:
                    raise ValueError("graph changed on reuse")
                if summary["routing"] != report["routing"] or summary["snapshot"] != report["snapshot"]["id"]:
                    raise ValueError("review summary differs from saved observations")
                rows[mode].append(dict(cli_seconds=elapsed, graph_seconds=graph["metrics"]["seconds"],
                                       summary_bytes=len(raw), report_bytes=len(full)))
    return {k: medians(v) for k, v in rows.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", type=Path, help="optional matching original ten-minute series")
    args = parser.parse_args()
    print(json.dumps(dict(recorded={k: recorded(k, args.private) for k in "ABC"}, local=local()), indent=2))
