"""Verify the public six-item submissions and replay their behavior without model calls."""
from pathlib import Path
from statistics import median
import tempfile

from study import ROOT, capture, harness, plan, prepare, rule_check

DATA = ROOT / "evals/results/0.2.2-six-for-amount"


def replay(key, start, row):
    patch = DATA / "patches" / (key + ".patch")
    if capture.sha(patch) != row["patch_sha256"]:
        raise ValueError(f"invalid patch digest for {key}")
    with tempfile.TemporaryDirectory() as temp:
        output = Path(temp).resolve()
        work = output / "project"
        prepare(key, start, work)
        before = harness.file_map(work / "tests")
        capture.git(work, "apply", "--index", "--binary", "--", str(patch))
        if capture.tree(work) != row["after_tree"]:
            raise ValueError(f"resulting tree differs for {key}")
        stats = capture.git(work, "apply", "--numstat", "-z", "--", str(patch))
        changes = [line.split(b"\t", 2) for line in stats.split(b"\0") if line]
        production = sum(int(a) + int(d) for a, d, path in changes if not path.startswith(b"tests/"))
        if (len(changes) != row["files"] or sum(int(a) + int(d) for a, d, _ in changes) != row["lines"]
                or production != row["production_lines"]):
            raise ValueError(f"size mismatch for {key}")
        remaining = harness.file_map(work / "tests")
        gates = capture.acceptance(work, output, "refactor")
        checks = {name: value["exit"] for name, value in gates["checks"].items()}
        six = rule_check(work, output)
        protected = not gates["protected_changed"] and all(remaining.get(k) == v for k, v in before.items())
        if (row["status"] != "captured" or checks != row["checks"] or six != row["six"]
                or protected != row["protected"] or row["passed"] != (gates["passed"] and six == 0 and protected)):
            raise ValueError(f"gate mismatch for {key}")


def main():
    protocol = capture.read(DATA / "protocol.json")
    if protocol != plan():
        raise ValueError("use the original release checkout to reproduce the pinned inputs")
    runs = capture.read(DATA / "results.json")
    if [r["slot"] for r in runs] != list(protocol["slots"]):
        raise ValueError("unexpected, missing or reordered submission")
    for row in runs:
        key = row["slot"]
        replay(key, protocol["slots"][key], row)
    print("Verified all patch digests, Git trees, sizes and acceptance outcomes.")
    for arm in "OABC":
        passed = [row for row in runs if row["slot"].endswith(arm) and row["passed"]]
        print(arm, len(passed), "passes", {metric: median(r[metric] for r in passed)
              for metric in ("seconds", "files", "lines", "production_lines", "input_tokens", "output_tokens")}
              if passed else {})


if __name__ == "__main__":
    main()
