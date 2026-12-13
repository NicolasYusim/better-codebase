"""Replay three patches, an early rejection and a flag after the final attempt."""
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
    late = not gap and not negative and "quantity == 0" in candidate
    limits = ["--max-attempts", "1", "--max-checks", "4"] if late else []
    baseline = replay.run_cli("diet", "capture", "--repo", repo, "--contract", folder / "contract.json",
                              *limits, *args)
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
    if late:
        flagged = replay.run_cli("diet", "flag", *args, "--snapshot", result["selected_snapshot"],
                                 "--reason", "No check covers negative quantities.")
        if (decision["status"] != "accepted" or flagged["selection_status"] != "unverified"
                or flagged["decisions"] != result["decisions"] or flagged["checks_used"] != result["checks_used"]
                or flagged["checks_used"] != flagged["max_checks"] or len(flagged["decisions"]) != flagged["max_attempts"]):
            raise ValueError("expected a late flag after both budgets were exhausted")
        row["late_flag"] = dict(status=flagged["selection_status"], reason=flagged["flags"][0]["reason"],
                                attempts=len(flagged["decisions"]), max_attempts=flagged["max_attempts"],
                                checks_used=flagged["checks_used"], max_checks=flagged["max_checks"],
                                journal_revision=flagged["journal_revision"])
    if gap:
        first, retry = result["decisions"]
        if (first["snapshot"] != retry["snapshot"] or first["status"] != "rejected" or first["checks"]
                or "limitations" in retry["proposal"] or retry["status"] != "unverified"
                or result["selected_snapshot"] != baseline["original_snapshot"]):
            raise ValueError("expected a blocked retry of the same tree after a reviewer rejection")
        row["prior"] = dict(status=first["status"], checks=first["checks"],
                            limitations=first["proposal"]["limitations"])
    return row


def retained_case():
    """Publish only synthetic inputs and outcomes from the guarded selection."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        repo = replay.setup(work, negative=False)
        import json
        contract = json.loads((work / "contract.json").read_bytes())
        case = work / "quantity"
        case.write_text("-1")
        (work / "check.py").write_text(replay.CHECK.replace("else -1", "else int(Path(sys.argv[2]).read_text())"))
        contract["criteria"]["range"] = "Reject negative quantities."
        contract["checks"].append(dict(id="range", covers=["range"], case_file=str(case),
                                       argv=["{python}", "-I", "{checks}/check.py", "negative", "{case}"]))
        replay.write_json(work/"contract.json", contract)
        def run(*args):
            return replay.run_cli("diet", *args, "--session", work/"session")
        def propose(old, new):
            patch = replay.patch(work, "delta", old, new)
            replay.write_json(work/"proposal", dict(purpose="Preserve checkout", reduction="Inline helper",
                              challenger="Check the range", requirements=["range"], verdict="try",
                              patch_sha256=hashlib.sha256(patch.read_bytes()).hexdigest()))
            return run("propose", "--proposal", work/"proposal", "--patch", patch)
        run("capture", "--repo", repo, "--contract", work/"contract.json")
        weak = replay.REDUCED.replace("< 1", "in (-1, 0)")
        first = propose(replay.ORIGINAL, weak)
        case.write_text("-2")
        late = propose(weak, weak+"# same rule\n")
        case.write_text("-1")
        checked = run("recheck", "--snapshot", first["selected_snapshot"], "--expect-revision", 2)
        fixed = propose(weak, replay.REDUCED)
        statuses = [batch["selection_status"] for batch in (first, late, checked, fixed)]
        replayed = checked["rechecks"][0]["checks"][-1]
        repair = fixed["decisions"][-1]["checks"][-1]
        if (statuses != ["accepted", "unverified", "unverified", "accepted"] or
                replayed["status"] != "failed" or repair["status"] != "passed" or
                replayed["replay_of"] != repair["replay_of"]):
            raise ValueError("unexpected retained input result")
        return dict(selections=statuses, output=replayed["output"].strip(), digest=replayed["replay_of"])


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
    return dict(version=VERSION, variants=rows, retained=retained_case())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="new JSON file")
    path = cli.parse_args().output
    if path.exists():
        cli.error("choose a new output file")
    replay.write_json(path, matrix())
