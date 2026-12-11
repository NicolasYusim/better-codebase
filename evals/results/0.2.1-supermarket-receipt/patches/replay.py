#!/usr/bin/env python3
"""Replay the retained participant edits and repeat the frozen acceptance gates."""
import argparse
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "experiments/supermarket-receipt"))
import capture
from host import harness


def replay(out):
    out.mkdir(parents=True, exist_ok=False)
    rows = capture.read(HERE / "manifest.json")
    for run_id in sorted({row["run_id"] for row in rows}):
        phases = {row["phase"]: row for row in rows if row["run_id"] == run_id}
        with tempfile.TemporaryDirectory(prefix="receipt-export-") as tmp:
            work = Path(tmp) / "project"
            capture.copy_source(capture.FIXTURE, work)
            capture.repository(work)
            for phase in ("refactor", "followup"):
                row = phases[phase]
                patch = HERE / row["file"]
                if (capture.sha(patch) != row["patch_sha256"] or capture.tree(work) != row["before_tree"]
                        or harness.fingerprint(harness.file_map(work)) != row["source_sha256"]):
                    raise ValueError(f"{run_id}/{phase}: input mismatch")
                capture.git(work, "apply", "--index", "--binary", "--", str(patch))
                if (capture.tree(work) != row["after_tree"]
                        or harness.fingerprint(harness.file_map(work)) != row["after_sha256"]):
                    raise ValueError(f"{run_id}/{phase}: replay mismatch")
                logs = out / run_id / phase
                logs.mkdir(parents=True)
                result = capture.acceptance(work, logs, phase)
                print(f"{run_id}/{phase}: {row['after_tree']} passed={result['passed']}", flush=True)
                if not result["passed"]:
                    return 1
    return 0


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True, help="new directory for check logs")
    sys.exit(replay(cli.parse_args().out.resolve()))
