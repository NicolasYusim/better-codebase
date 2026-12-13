"""Replay three patches, two suites and a retry after a reviewer flags a gap."""
import argparse
import hashlib
from pathlib import Path
import tempfile

import replay
from bc_core import VERSION


def compare(folder, candidate, negative, gap=False):
    repo = replay.setup(folder, negative=negative)
    session = folder / "session"
    args = ["--session", session]
    baseline = replay.run_cli("diet", "capture", "--repo", repo, "--contract", folder / "contract.json", *args)
    if baseline["baseline_unverified"] or any(c["status"] != "passed" for c in baseline["baseline"]):
        raise ValueError("checkout baseline failed")
    patch = replay.patch(folder, "delta.patch", replay.ORIGINAL, candidate)
    proposal = folder / "proposal.json"
    record = {
        "purpose": "Reject nonpositive quantities through checkout.charge.",
        "reduction": "Test this reduction against the selected suite.",
        "challenger": "The public caller must preserve the error and positive total.",
        "requirements": ["public", *baseline["contract"]["criteria"]],
        "verdict": "try", "patch_sha256": hashlib.sha256(patch.read_bytes()).hexdigest(),
    }
    command = ["diet", "propose", "--proposal", proposal, "--patch", patch, *args]
    if gap:
        replay.write_json(proposal, dict(record, verdict="reject", limitations=[
            "Patch B changes the guard. No check covers negative quantities."]))
        replay.run_cli(*command)
    # The retry deliberately omits the warning. Only the journal can supply it.
    replay.write_json(proposal, record)
    result = replay.run_cli(*command)
    decision = result["decisions"][-1]
    if decision["parent_snapshot"] != baseline["original_snapshot"]:
        raise ValueError("candidate started on another snapshot")
    row = dict(status=decision["status"], reason=decision["reason"], patch=patch.read_text(encoding="utf8"),
               checks={c["id"]: dict(status=c["status"], output=c["output"].strip())
                       for c in decision["checks"]})
    if gap:
        first, retry = result["decisions"]
        if (first["snapshot"] != retry["snapshot"] or first["status"] != "rejected" or first["checks"]
                or "limitations" in retry["proposal"] or retry["status"] != "unverified"
                or result["selected_snapshot"] != baseline["original_snapshot"]):
            raise ValueError("expected a blocked retry of the same tree after a reviewer rejection")
        row["prior"] = dict(status=first["status"], checks=first["checks"],
                            limitations=first["proposal"]["limitations"])
    return row


def matrix():
    variants = {"inline": replay.REDUCED, "zero": replay.REDUCED.replace("< 1", "== 0"),
                "remove": replay.BASE}
    rows = {}
    for name, candidate in variants.items():
        row = {}
        for suite in (("basic", "gap", "extended") if name == "zero" else ("basic", "extended")):
            with tempfile.TemporaryDirectory() as tmp:
                result = compare(Path(tmp).resolve(), candidate, suite == "extended", suite == "gap")
            patch = result.pop("patch")
            if row.setdefault("patch", patch) != patch:
                raise ValueError("the tested patch changed between suites")
            row[suite] = result
        rows[name] = row
    return dict(version=VERSION, variants=rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="new JSON file")
    path = cli.parse_args().output
    if path.exists():
        cli.error("choose a new output file")
    replay.write_json(path, matrix())
