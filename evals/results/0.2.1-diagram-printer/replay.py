"""Replay DiagramPrinter patches, or apply accepted HTML changes directly to the original fixture."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from inspect_outputs import FROZEN, archived_protocol_hash, render, study


def check_tree(work, identity, contents):
    if study.capture.tree(work) != identity or study.harness.fingerprint(study.harness.file_map(work)) != contents:
        raise ValueError("Git tree or content inventory differs from the recorded capture")


def patch_file(bundle, name, phase, row):
    if row.get("patch_withheld"):
        return None
    if not row.get("patch_bytes"):
        return None
    relative = f"patches/{name}-{phase}.patch"
    if row.get("patch") != relative:
        raise ValueError(f"{name}/{phase}: unexpected patch path")
    path = bundle / relative
    if path.is_symlink() or study.capture.sha(path) != row["patch_sha256"] or path.stat().st_size != row["patch_bytes"]:
        raise ValueError(f"{name}/{phase}: patch bytes differ")
    return path


def apply(work, patch):
    if patch is not None:
        study.capture.git(work, "apply", "--index", "--binary", "--", str(patch))


def compare_sample(work, bundle, row):
    if not row.get("raw_sha256"):
        return None
    relative = f"html/{row['run_id']}.txt"
    if row["raw"] != relative or study.capture.sha(bundle / relative) != row["raw_sha256"]:
        raise ValueError("recorded example differs from the manifest")
    try:
        raw = render(work).encode("utf-8")
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return hashlib.sha256(raw).hexdigest() == row["raw_sha256"]


def replay_chain(bundle, work, directory, name, phases):
    results = {}
    complete_input = True
    for phase in ("review", "refactor", "followup"):
        row = phases[phase]
        status = row["status"]
        if status in {"skipped", "not-run"}:
            results[phase] = status
            continue
        if not complete_input or row.get("patch_withheld") or not row.get("patch_replayed"):
            results[phase] = "unavailable for public replay"
            complete_input = False
            continue
        check_tree(work, row["before_tree"], row["source_sha256"])
        apply(work, patch_file(bundle, name, phase, row))
        check_tree(work, row["after_tree"], row["after_sha256"])
        results[phase] = "tree matched"
        if phase == "review" or status != "captured":
            continue
        checks = directory / phase
        checks.mkdir()
        passed = study.acceptance(work, checks, phase)["passed"]
        if passed != row["accepted"]:
            raise ValueError(f"{name}/{phase}: acceptance outcome changed")
        results[phase] = "tree and acceptance matched"
        if phase == "followup" and passed and compare_sample(work, bundle, row) is False:
            raise ValueError(f"{name}/{phase}: example changed")
    return results


def replay_html_on_baseline(bundle, work, logs, name, row):
    if row["status"] != "captured" or row["accepted"] is not True:
        return {"status": "no accepted HTML follow-up"}
    if row.get("patch_withheld"):
        return {"status": "patch withheld"}
    patch = patch_file(bundle, name, "followup", row)
    try:
        apply(work, patch)
    except subprocess.CalledProcessError as exc:
        (logs / "git-apply.stderr").write_bytes(exc.stderr)
        return {"status": "unchanged patch did not apply"}
    result = study.acceptance(work, logs, "followup")
    outcome = {"status": "acceptance passed" if result["passed"] else "acceptance failed",
               "checks": {key: value["exit"] for key, value in result["checks"].items()},
               "sample_matches_recorded": None}
    if result["passed"]:
        outcome["sample_matches_recorded"] = compare_sample(work, bundle, row)
    return outcome


def replay(bundle, logs, baseline):
    manifest = study.capture.read(bundle / "manifest.json")
    protocol = study.capture.read(FROZEN)
    if (manifest.get("study") != "diagram-printer" or manifest["protocol_sha256"] != archived_protocol_hash()
            or manifest["source"] != protocol["source"]):
        raise ValueError("incorrect patch bundle")
    for name in ("checks.py", "run.py"):
        path = study.HERE / name
        if study.capture.sha(path) != protocol["inputs"][path.relative_to(study.ROOT).as_posix()]:
            raise ValueError(f"the frozen acceptance implementation changed: {name}")
    names = [f"block-{i:02}-{arm}" for i in range(1, 7) for arm in "ABC"]
    if set(manifest["trajectories"]) != set(names):
        raise ValueError("manifest must account for all 18 trajectories")
    logs.mkdir(parents=True, exist_ok=False)
    results = {}
    for name in names:
        phases = manifest["trajectories"][name]
        directory = logs / name
        directory.mkdir()
        with tempfile.TemporaryDirectory(prefix="diagram-replay-") as tmp:
            work = Path(tmp) / "project"
            study.capture.copy_source(study.FIXTURE, work)
            study.capture.repository(work)
            check_tree(work, manifest["source"]["tree"], manifest["source"]["source_sha256"])
            if baseline:
                results[name] = replay_html_on_baseline(bundle, work, directory, name, phases["followup"])
            else:
                results[name] = replay_chain(bundle, work, directory, name, phases)
            print(name, json.dumps(results[name]), flush=True)
    summary = {"mode": "html-on-baseline" if baseline else "recorded-chain",
               "manifest_sha256": study.capture.sha(bundle / "manifest.json"), "results": results}
    if baseline:
        summary["interpretation"] = ("Direct application uses each unchanged HTML patch. A failed application can "
                                     "reflect different patch context. Inspect the source and test logs to assess "
                                     "whether the implementation uses a refactor-specific dependency.")
    (logs / "replay.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--bundle", type=Path, default=Path(__file__).resolve().parent / "outputs")
    cli.add_argument("--out", type=Path, required=True, help="new private directory for results and check logs")
    cli.add_argument("--html-on-baseline", action="store_true",
                     help="try the unchanged HTML patch without its preceding refactoring")
    args = cli.parse_args()
    replay(args.bundle.resolve(), args.out.resolve(), args.html_on_baseline)
