"""Reveal sealed ballots, export the submitted and judged patches, and replay the public bundle."""
import argparse
import importlib.util
import itertools
from pathlib import Path
import shutil
import tempfile

import implement
from protocol import FIXTURES, HERE, ROOT, capture, harness, settings
from capture import read
from harness import write_json as save


# Use the same rule as the preceding study for participant-controlled text.
_policy_path = ROOT / "evals/results/0.2.1-supermarket-receipt-review-600/inspect_outputs.py"
_spec = importlib.util.spec_from_file_location("receipt_export_screen", _policy_path)
policy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(policy)


def export_text(source, bundle, target):
    """Copy exact bytes or retain their digest and the reason for withholding."""
    entry = {"sha256": capture.sha(source), "bytes": source.stat().st_size}
    try:
        policy.screen(source.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, policy.Withheld):
        entry["withheld"] = "privacy or binary-content screen"
    else:
        dest = bundle / target
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        entry["file"] = target
    return entry


def check_tree(work, git_tree, digest):
    if capture.tree(work) != git_tree or harness.fingerprint(harness.file_map(work)) != digest:
        raise ValueError("fixture or patch content differs from the sealed Git tree or file inventory")


def replay_one(case, row, patch):
    """Independently apply the *exported* patch to the kata, including its original test suite."""
    if capture.sha(patch) != row["patch_sha256"]:
        raise ValueError("patch checksum mismatch")
    with tempfile.TemporaryDirectory(prefix="diff-check-replay-") as tmp:
        work = Path(tmp) / "project"
        capture.copy_source(FIXTURES[case], work)
        capture.repository(work)
        check_tree(work, row["before_tree"], row["source_sha256"])
        if patch.stat().st_size:
            capture.git(work, "apply", "--index", "--binary", "--", str(patch.resolve()))
        check_tree(work, row["after_tree"], row["after_sha256"])
        checks = Path(tmp) / "checks"
        checks.mkdir()
        result = implement.acceptance(case, work, checks)
    exits = {k: v["exit"] for k, v in result["checks"].items()}
    if not result["passed"] or exits != row["checks"]:
        raise ValueError(f"{case} {row['run_id']} failed independent replay")
    return {"tree_verified": True, "checks": exits}


def public_run(case, directory, bundle, protocol):
    record = implement.verify_run(directory, protocol)
    keys = ("run_id", "arm", "block", "status", "accepted", "model_observed", "effective_effort",
            "protocol_sha256", "review_sha256", "task_sha256", "skills_sha256", "graph_mode",
            "before_tree", "source_sha256", "after_tree", "after_sha256", "patch_sha256", "patch_replayed")
    row = {k: record.get(k) for k in keys}
    row["raw_run_sha256"] = capture.sha(directory / "run.json")
    if record.get("error"):
        try:
            policy.screen(record["error"])
        except policy.Withheld:
            row["error"] = "diagnostic withheld by privacy screen"
        else:
            row["error"] = record["error"]
    check_file = directory / "acceptance.json"
    if check_file.is_file():
        row["checks"] = {k: v["exit"] for k, v in read(check_file)["checks"].items()}
    patch = directory / "change.patch"
    if patch.is_file():
        if (directory / "nonregular.json").exists():
            row["patch"] = {"sha256": capture.sha(patch), "withheld": "non-regular submission"}
        else:
            row["patch"] = export_text(patch, bundle, f"patches/{case}/{directory.name}.patch")
    if record["accepted"] is True:
        exported = row["patch"].get("file")
        row["independent_replay"] = replay_one(case, row, bundle / exported if exported else patch)
    return row


def summarize(blocks):
    winners = {arm: 0 for arm in "ABC"}
    ties = unjudged = 0
    pairs = {(left, right): {left: 0, right: 0, "tie": 0, "unavailable": 0}
             for left, right in itertools.combinations("ABC", 2)}
    for block in blocks:
        ranking = block.get("ranking", [])
        if not ranking:
            unjudged += 1
        elif len(ranking[0]) == 1:
            winners[ranking[0][0]] += 1
        else:
            ties += 1
        places = {arm: i for i, group in enumerate(ranking) for arm in group}
        for (left, right), counts in pairs.items():
            if left not in places or right not in places:
                counts["unavailable"] += 1
            elif places[left] == places[right]:
                counts["tie"] += 1
            else:
                winner = left if places[left] < places[right] else right
                counts[winner] += 1
    return {"scheduled": len(blocks), "ranked": len(blocks) - unjudged,
            "ranked_triplets": sum(sum(map(len, b.get("ranking", []))) == 3 for b in blocks),
            "sole_winners": winners, "shared_first": ties, "unjudged": unjudged,
            "pairwise": {left + "_vs_" + right: counts for (left, right), counts in pairs.items()}}


def aggregate(blocks):
    return {**{case: summarize([b for b in blocks if b["case"] == case]) for case in FIXTURES},
            "both": summarize(blocks)}


def release(series, dest):
    import blind
    protocol = settings(series)
    if dest.exists() or dest.is_relative_to(series) or series.is_relative_to(dest):
        raise ValueError("choose a new result directory separate from the private capture")
    # Require *both* anonymous batches to be complete before decoding any ranking.
    for case in FIXTURES:
        blind.verify_case(series, case)
    seal_hashes = {case: capture.sha(series / "ballots" / case / "seal.json") for case in FIXTURES}
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".diff-check-export-", dir=dest.parent) as staging:
        bundle = Path(staging) / "data"
        bundle.mkdir()
        (bundle / ".gitattributes").write_text(
            "# Preserve the checksummed bytes on checkout.\n*.json -text\n*.patch -text -whitespace\n",
            encoding="utf-8")
        for case in FIXTURES:
            (bundle / "ballots" / case).mkdir(parents=True)
            shutil.copyfile(series / "ballots" / case / "seal.json", bundle / "ballots" / case / "seal.json")
        save(bundle / "ballots/seal.json", {"case_seals_sha256": seal_hashes,
             "protocol_sha256": capture.sha(series / "protocol.json")})
        keyfile = series / "private/blinding.json"
        if capture.sha(keyfile) != protocol["blinding_sha256"]:
            raise ValueError("revealed key differs from frozen commitment")
        shutil.copyfile(series / "protocol.json", bundle / "protocol.json")
        shutil.copyfile(keyfile, bundle / "blinding.json")
        mapping = read(keyfile)
        runs, blocks = {}, []
        for case in FIXTURES:
            runs[case] = {}
            for i in range(1, 7):
                number = f"{i:02}"
                aliases = mapping[case][number]
                for arm in "ABC":
                    slot = f"block-{number}-{arm}"
                    runs[case][slot] = public_run(case, series / case / slot, bundle, protocol)
                packet = series / "private/judges" / case / number / "materials"
                ballot_file = series / "ballots" / case / number / "ballot.json"
                ballot = read(ballot_file)
                packet_id = f"ballots/{case}/{number}-inputs.json"
                shutil.copyfile(packet.parent / "binding.json", bundle / packet_id)
                outcomes = read(packet / "outcomes.json")
                block = {"case": case, "block": i, "ballot_status": ballot["status"],
                         "eligible_arms": sorted(aliases[x] for x in ballot["eligible"]),
                         "ballot": export_text(ballot_file, bundle, f"ballots/{case}/{number}.json"),
                         "inputs": packet_id, "anonymous_outcomes": outcomes, "presented_patches": {}}
                if ballot["status"] == "captured":
                    block["ranking"] = [[aliases[x] for x in group] for group in ballot["ranking"]]
                for alias in "XYZ":
                    presented = packet / alias / "change.patch"
                    if presented.is_file():
                        block["presented_patches"][alias] = export_text(
                            presented, bundle, f"judged/{case}/{number}-{alias}.patch")
                blocks.append(block)
        save(bundle / "runs.json", runs)
        save(bundle / "summary.json", {"arms": {"A": "ordinary Sol", "B": "old skill", "C": "new skill"},
             "blocks": blocks, "totals": aggregate(blocks)})
        save(bundle / "SHA256SUMS.json", harness.file_map(bundle))
        verify_bundle(bundle)
        bundle.rename(dest)


def verify_bundle(bundle):
    files = harness.file_map(bundle)
    files.pop("SHA256SUMS.json")
    if files != read(bundle / "SHA256SUMS.json"):
        raise ValueError("result bundle differs from its checksum inventory")
    protocol = read(bundle / "protocol.json")
    protocol_sha = capture.sha(bundle / "protocol.json")
    inputs = protocol["inputs"]
    # The archived ballots seal the private protocol. Only this exact published copy maps to it.
    if protocol_sha == "f1f9abba42bd29716841f6c4e5e1a20fbe0a40380a45e89a13d2a73beb5dddbd":
        protocol_sha = protocol["private_protocol_sha256"]
        inputs = {**inputs, **protocol.get("published_input_sha256", {})}
    if (protocol["blinding_sha256"] != capture.sha(bundle / "blinding.json")
            or any(capture.sha(ROOT / path) != digest for path, digest in inputs.items())):
        raise ValueError("frozen protocol inputs differ")
    key = read(bundle / "blinding.json")
    seals = {case: capture.sha(bundle / "ballots" / case / "seal.json") for case in FIXTURES}
    if read(bundle / "ballots/seal.json") != {"case_seals_sha256": seals, "protocol_sha256": protocol_sha}:
        raise ValueError("combined ballot seal differs")
    summary = read(bundle / "summary.json")
    runs = read(bundle / "runs.json")
    expected = {(case, block) for case in FIXTURES for block in range(1, 7)}
    blocks = summary["blocks"]
    if len(blocks) != len(expected) or {(b["case"], b["block"]) for b in blocks} != expected:
        raise ValueError("summary is missing one or more blocks")
    if summary["totals"] != aggregate(blocks):
        raise ValueError("rankings and totals disagree")
    for block in blocks:
        case, number = block["case"], f"{block['block']:02d}"
        seal = read(bundle / "ballots" / case / "seal.json")
        if seal["protocol_sha256"] != protocol_sha or seal["ballots"][number] != block["ballot"]["sha256"]:
            raise ValueError("anonymous ballot is not covered by its original seal")
        aliases = key[case][number]
        packet = read(bundle / block["inputs"])
        if packet["source_sha256"] != protocol["source"][case]["source_sha256"] or packet["protocol_sha256"] != protocol_sha:
            raise ValueError("judging input belongs to a different fixture or freeze")
        eligible = []
        for alias, arm in aliases.items():
            row = runs[case][f"block-{number}-{arm}"]
            bound = packet["inputs"][alias]
            outcome = block["anonymous_outcomes"][alias]
            if (row["source_sha256"] != protocol["source"][case]["source_sha256"]
                    or row["review_sha256"] != protocol["reviews"][case]
                    or row["skills_sha256"] != protocol["skills"][arm]
                    or row["graph_mode"] != protocol["graph"] or row["protocol_sha256"] != protocol_sha
                    or bound["run_sha256"] != row["raw_run_sha256"]):
                raise ValueError("frozen condition differs from public run")
            if row["status"] == "captured" and row["accepted"] is True:
                if bound["original_patch_sha256"] != row["patch_sha256"]:
                    raise ValueError("accepted patch differs from the judge's bound submission")
            elif outcome["eligible"]:
                raise ValueError("unsuccessful implementation was eligible for judging")
            shown = block["presented_patches"].get(alias)
            if outcome["eligible"]:
                if (not shown or bound["presented_patch_sha256"] != shown["sha256"]
                        or ("file" in shown and capture.sha(bundle / shown["file"]) != shown["sha256"])):
                    raise ValueError("judged patch differs from bound submission")
                eligible.append(arm)
            elif shown is not None or "presented_patch_sha256" in bound:
                raise ValueError("ineligible alias has a presented patch")
        if sorted(eligible) != block["eligible_arms"]:
            raise ValueError("ballot eligibility differs from the anonymous packet")
        if "file" in block["ballot"]:
            path = bundle / block["ballot"]["file"]
            if capture.sha(path) != block["ballot"]["sha256"]:
                raise ValueError("published ballot bytes differ from the sealed ballot")
            ballot = read(path)
            ranked = [[aliases[x] for x in tier] for tier in ballot.get("ranking", [])]
            if (ranked != block.get("ranking", []) or ballot["status"] != block["ballot_status"]
                    or ballot["materials_sha256"] != packet["materials_sha256"]):
                raise ValueError("decoded ranking or status differs from the anonymous ballot")
    return runs


def replay(bundle):
    runs = verify_bundle(bundle)
    for case in FIXTURES:
        for name, row in runs[case].items():
            if row["accepted"] is not True:
                print(case, name, "no accepted submission", flush=True)
            elif "file" not in row["patch"]:
                print(case, name, "patch withheld from public replay", flush=True)
            else:
                actual = replay_one(case, row, bundle / row["patch"]["file"])
                if row["independent_replay"] != actual:
                    raise ValueError("replay outcome differs")
                print(case, name, "tree and acceptance matched", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="private series for export, or public bundle with --replay")
    parser.add_argument("destination", nargs="?", type=Path, help="new local bundle directory for export")
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.replay == bool(args.destination):
        parser.error("use SERIES NEW_BUNDLE, or --replay BUNDLE")
    if args.replay:
        replay(args.source.resolve())
    else:
        release(args.source.resolve(), args.destination.resolve())
