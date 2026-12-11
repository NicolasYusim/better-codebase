"""Apply the distributed patches to the pinned fixture and rerun their acceptance checks."""

import argparse
from pathlib import Path
import tempfile

from inspect_outputs import capture, harness


def check_tree(work, tree, contents):
    if capture.tree(work) != tree or harness.fingerprint(harness.file_map(work)) != contents:
        raise ValueError("tree or content inventory differs from the recorded capture")


def replay(bundle, logs):
    manifest = capture.read(bundle / "manifest.json")
    logs.mkdir(parents=True, exist_ok=False)
    for name, phases in manifest["trajectories"].items():
        with tempfile.TemporaryDirectory(prefix="receipt-replay-") as tmp:
            work = Path(tmp) / "project"
            capture.copy_source(capture.FIXTURE, work)
            capture.repository(work)
            for phase in ("refactor", "followup"):
                row = phases[phase]
                if row["status"] == "skipped":
                    continue
                check_tree(work, row["before_tree"], row["source_sha256"])
                if row.get("patch_withheld"):
                    raise ValueError(f"{name}/{phase}: patch is private")
                if row["patch_bytes"]:
                    patch = bundle / row["patch"]
                    if capture.sha(patch) != row["patch_sha256"]:
                        raise ValueError(f"{name}/{phase}: patch digest differs")
                    capture.git(work, "apply", "--index", "--binary", "--", str(patch))
                check_tree(work, row["after_tree"], row["after_sha256"])
                if row["status"] == "captured":
                    path = logs / name / phase
                    path.mkdir(parents=True)
                    passed = capture.acceptance(work, path, phase)["passed"]
                    if passed != row["accepted"]:
                        raise ValueError(f"{name}/{phase}: acceptance outcome changed")
                    print(f"{name}/{phase} {row['after_tree']} passed={passed}", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True, help="new directory for acceptance logs")
    args = cli.parse_args()
    replay(Path(__file__).resolve().parent / "outputs", args.out.resolve())
