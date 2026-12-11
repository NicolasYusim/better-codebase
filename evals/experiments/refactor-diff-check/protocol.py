"""Freeze the two common-review comparisons and verify their local inputs."""
import argparse
import datetime
import hashlib
import io
import itertools
import json
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SHARED = HERE.parent / "supermarket-receipt"
sys.path.insert(0, str(SHARED))
import capture
from host import EFFORT, MODEL, harness

OLD = "fa9295a74bf51c83bcb6ed680dfe2716bc2daee0"
CHANGED = "better-codebase/references/safe-implementation.md"
FIXTURES = {case: ROOT / "evals/cases/refactoring" / name / "repo"
            for case, name in (("receipt", "supermarket-receipt"), ("diagram", "diagram-printer"))}
ORDERS = ["".join(p) for p in itertools.permutations("ABC")]


def skill_files(arm):
    if arm == "A":
        return {}
    if arm == "C":
        base = ROOT / "skills"
        return {p: (base / p).read_bytes() for p in harness.file_map(base)}
    if arm != "B":
        raise ValueError(f"unknown arm {arm!r}")
    archive = subprocess.check_output(["git", "archive", "--format=tar", OLD, "skills"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        return {m.name.removeprefix("skills/"): tar.extractfile(m).read()
                for m in tar.getmembers() if m.isfile()}


def skill_manifest():
    variants = {}
    for arm in "ABC":
        variants[arm] = {p: hashlib.sha256(b).hexdigest() for p, b in skill_files(arm).items()}
    old, new = variants["B"], variants["C"]
    if set(old) != set(new) or [p for p in old if old[p] != new[p]] != [CHANGED]:
        raise ValueError("the treatments must differ in the safe implementation reference alone")
    return {arm: harness.fingerprint(files) for arm, files in variants.items()}


def inputs():
    paths = [HERE / s for s in ("design.md", "protocol.py", "implement.py", "blind.py")]
    for folder in [HERE / "prompts", HERE / "reviews", *FIXTURES.values()]:
        paths.extend(folder / name for name in harness.file_map(folder))
    paths += list((ROOT / "evals").glob("*.py"))
    paths += [SHARED / n for n in ("host.py", "capture.py", "checks.py", "requirements.lock",
                                  "preflight.py", "run.py", "reporting.py")]
    paths += [HERE.parent / "diagram-printer" / n for n in ("checks.py", "run.py")]
    return {p.relative_to(ROOT).as_posix(): capture.sha(p) for p in sorted(paths)}


def environment():
    return {"os": platform.platform(), "python": sys.version,
            "git": harness.run_cmd(["git", "--version"], HERE),
            "dependencies": sorted(harness.run_cmd([sys.executable, "-m", "pip", "freeze"], HERE).splitlines())}


def freeze(series):
    files = inputs()
    skills = skill_manifest()
    source = {}
    for case, fixture in FIXTURES.items():
        with tempfile.TemporaryDirectory(prefix="shared-review-base-") as tmp:
            work = Path(tmp) / "project"
            tree_files = capture.copy_source(fixture, work)
            capture.repository(work)
            source[case] = dict(tree=capture.tree(work), commit=capture.state(work)["head"],
                                source_sha256=harness.fingerprint(tree_files))
    series.mkdir(mode=0o700, parents=True, exist_ok=False)
    secret = series / "private" / "blinding.json"
    secret.parent.mkdir(mode=0o700)
    # Six balanced permutations have low entropy. Keep the commitment opaque until decoding.
    mappings = {"nonce": secrets.token_hex(32)}
    for case in FIXTURES:
        permutations = ORDERS.copy()
        secrets.SystemRandom().shuffle(permutations)
        mappings[case] = {f"{i:02}": dict(zip("XYZ", perm)) for i, perm in enumerate(permutations, 1)}
    harness.write_json(secret, mappings)
    secret.chmod(0o600)
    record = dict(schema=1, study="refactor-diff-check", old_commit=OLD,
                  frozen_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  source=source, skills=skills, changed_skill_file=CHANGED,
                  reviews={case: capture.sha(HERE / "reviews" / f"{case}.md") for case in FIXTURES},
                  graph="off", orders={"receipt": ORDERS, "diagram": list(reversed(ORDERS))},
                  blinding_sha256=capture.sha(secret), inputs=files, implementation_sha256=harness.fingerprint(files),
                  host_version=harness.run_cmd(["codex", "--version"], HERE), model=MODEL, effort=EFFORT,
                  environment=environment(), deadlines_seconds={"refactor": 600, "judge": 600}, attempts_per_slot=1)
    harness.write_json(series / "protocol.json", record)
    return record


def settings(series):
    series = Path(series)
    protocol = capture.read(series / "protocol.json")
    if (protocol["inputs"] != inputs() or protocol["implementation_sha256"] != harness.fingerprint(protocol["inputs"])
            or protocol["skills"] != skill_manifest() or protocol["environment"] != environment()
            or protocol["host_version"] != harness.run_cmd(["codex", "--version"], HERE)
            or protocol["blinding_sha256"] != capture.sha(series / "private/blinding.json")):
        raise ValueError("frozen study input, environment, or blinding key changed")
    return protocol


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze", "verify"])
    parser.add_argument("series", type=Path)
    args = parser.parse_args()
    record = freeze(args.series) if args.action == "freeze" else settings(args.series)
    print(json.dumps(dict(study=record["study"], frozen_inputs=len(record["inputs"]),
                          protocol_sha256=capture.sha(args.series / "protocol.json"))))
