"""Compare the protocol as delivered to participants across the two recorded series."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, label):
    if not condition:
        raise ValueError(label)


def audit(previous, current):
    old, new = (json.loads((p / "protocol.json").read_text()) for p in (previous, current))
    for key in ("orders", "source", "host_version", "host", "model", "effort", "environment",
                "grading", "partial_graph_rule", "retries", "token_and_tool_limits", "first_showcase_block"):
        require(old[key] == new[key], key)
    require(old["deadlines_seconds"] == {"review": 180, "refactor": 600, "followup": 300}, "old deadlines")
    require(new["deadlines_seconds"] == {"review": 600, "refactor": 600, "followup": 300}, "new deadlines")
    old_inputs, new_inputs = old["inputs"], new["inputs"]
    require(old_inputs.keys() == new_inputs.keys(), "frozen input names")
    changed = sorted(k for k in old_inputs if old_inputs[k] != new_inputs[k])
    require(changed == ["evals/experiments/supermarket-receipt/README.md",
                        "evals/experiments/supermarket-receipt/run.py"], "changed inputs")

    # The historical series has no C refactor. Its C review has the same treatment
    # appendix that the runner delivers again during refactoring.
    reference_common = {p: digest(previous / "block-01-A" / p / "common.txt")
                        for p in ("review", "refactor", "followup")}
    reference_appendix = {a: digest(previous / f"block-01-{a}/review/appendix.txt") for a in "ABC"}
    reference_neutral = digest(previous / "block-01-A/followup/prompt.txt")
    expected_settings = [{"model": new["model"], "effort": new["effort"]}]
    protocol_hash = digest(current / "protocol.json")
    totals = Counter()
    for number, order in enumerate(new["orders"], 1):
        for arm in order:
            folder = current / f"block-{number:02}-{arm}"
            for phase, deadline in new["deadlines_seconds"].items():
                directory = folder / phase
                record = json.loads((directory / "run.json").read_text())
                label = f"{folder.name}/{phase}"
                require(record["protocol_sha256"] == protocol_hash, label)
                totals["slots"] += 1
                if record["status"] == "skipped":
                    totals["skipped"] += 1
                    continue
                require(record["budget_seconds"] == deadline, label + " deadline")
                require(record.get("host_turn_settings") == expected_settings, label + " host settings")
                require(digest(directory / "common.txt") == reference_common[phase], label + " common prompt")
                totals["observed_host_and_budget"] += 1
                if phase == "followup":
                    require(not (directory / "appendix.txt").read_bytes(), label + " neutral appendix")
                    require(digest(directory / "prompt.txt") == reference_neutral, label + " neutral prompt")
                    upstream = json.loads((folder / "refactor/run.json").read_text())
                    require(upstream["accepted"] and record["source_sha256"] == upstream["after_sha256"]
                            and record["before_tree"] == upstream["after_tree"], label + " accepted source")
                    totals["identical_neutral_prompt_and_own_source"] += 1
                else:
                    require(digest(directory / "appendix.txt") == reference_appendix[arm], label + " appendix")
                    if phase == "refactor":
                        review = folder / "review/response.txt"
                        require(record["review_response_sha256"] == digest(review)
                                and review.read_bytes() in (directory / "prompt.txt").read_bytes(), label + " review")
                        totals["own_review_embedded"] += 1
    return {"reference_protocol_sha256": digest(previous / "protocol.json"),
            "current_protocol_sha256": protocol_hash, "changed_inputs": changed,
            "frozen_input_count": len(new_inputs), "counts": dict(totals),
            "common_prompt_sha256_by_phase": reference_common,
            "treatment_appendix_sha256_by_arm": reference_appendix, "neutral_prompt_sha256": reference_neutral}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("previous", type=Path)
    cli.add_argument("current", type=Path)
    args = cli.parse_args()
    print(json.dumps(audit(args.previous, args.current), indent=2))
