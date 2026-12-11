"""Compare sealed implementations in independent read-only sessions before decoding the aliases."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from protocol import FIXTURES, HERE, settings

sys.path.insert(0, str(HERE.parent / "supermarket-receipt"))
import capture
import host
from inventory import file_map, fingerprint


ALIASES = ("X", "Y", "Z")
RUBRIC = HERE / "prompts/judge.md"
IDENTIFIER = re.compile(
    r"""(?ix)(?:\b(?:better[-_ ]codebase|codex|openai|chatgpt|gpt[-_][\w.-]+|sol\s+medium)\b
    |\b(?:condition|treatment|arm)\s*[-:=]?\s*[ABC]\b
    |\bblock[-_ ]?\d{1,2}[-_ ][ABC]\b|\b(?:old|new|original|modified)\s+skill\b
    |--graph(?:\s+|=)(?:off|build)|\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b
    |(?:/(?:Users|home|private|var/folders|tmp)/|[A-Z]:[\\/]Users[\\/])[^\s"'<>]*
    |\b\d{4}-\d{2}-\d{2}(?:T[\d:.+Z-]+)?\b)"""
)
SENSITIVE = re.compile(r"(?i)\b(?:sk-|ghp_|github_pat_|AKIA|xox[bp]-)[\w-]{10,}|"
                       r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bBearer\s+[\w.+/=-]{10,}")


class Unrepresentable(ValueError):
    """Exclude a single patch whose code cannot be shared with the blind judge."""


def check(condition, message):
    if not condition:
        raise ValueError(message)


def neutral(text):
    if SENSITIVE.search(text) or any(not c.isprintable() and c not in "\n\r\t\u00a0" for c in text):
        raise Unrepresentable("opaque or sensitive participant material")
    return IDENTIFIER.sub("[redacted]", text)


def save(path, doc):
    pending = path.with_suffix(".pending")
    host.harness.write_json(pending, doc)
    pending.replace(path)


def present_patch(out, folder):
    patch = (out / "change.patch").read_bytes().decode("utf8")
    if "GIT binary patch" in patch:
        raise Unrepresentable("opaque binary patch")
    # The index header identifies an exact submission; Git's other headers retain paths and mode changes.
    view = neutral(re.sub(r"(?m)^index [0-9a-f]+\.\.[0-9a-f]+(?: [0-7]+)?\n", "", patch))
    (folder / "change.patch").write_text(view, encoding="utf8")
    for name in file_map(out / "after"):
        rel = Path(neutral(name))
        if rel.is_absolute() or ".." in rel.parts:
            raise Unrepresentable("invalid anonymous path")
        dest = folder / "after" / rel
        if dest.exists():
            raise Unrepresentable("colliding anonymous source paths")
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_text(neutral((out / "after" / name).read_bytes().decode("utf8")), encoding="utf8")


def materialize(series, case, number, materials, config):
    from implement import verify_run

    mapping = capture.read(series / "private/blinding.json")[case][number]
    check(set(mapping) == set(ALIASES) and sorted(mapping.values()) == list("ABC"), "invalid alias permutation")
    materials.mkdir()
    shutil.copyfile(HERE / "reviews" / f"{case}.md", materials / "review.md")
    outcomes, bound = {}, {}
    for alias in ALIASES:
        out = series / case / f"block-{number}-{mapping[alias]}"
        record = verify_run(out, config)
        eligible = record["status"] == "captured" and record["accepted"] is True
        outcomes[alias] = {"eligible": eligible}
        bound[alias] = {"run_sha256": capture.sha(out / "run.json")}
        if not eligible:
            continue
        accepted = capture.read(out / "acceptance.json")
        outcomes[alias]["checks"] = {name: "passed" for name, item in accepted["checks"].items()
                                     if item["exit"] == 0}
        check(accepted["passed"] and len(outcomes[alias]["checks"]) == len(accepted["checks"]),
              "eligibility disagrees with acceptance")
        folder = materials / alias
        folder.mkdir()
        bound[alias]["original_patch_sha256"] = record["patch_sha256"]
        try:
            present_patch(out, folder)
        except (UnicodeError, Unrepresentable):
            shutil.rmtree(folder)
            outcomes[alias].update(eligible=False, reason="Patch could not be presented anonymously.")
        else:
            bound[alias]["presented_patch_sha256"] = capture.sha(folder / "change.patch")
    save(materials / "outcomes.json", outcomes)
    return bound


def usable_text(text):
    return isinstance(text, str) and text.strip() and neutral(text) == text


def validated(answer, eligible, materials):
    body = answer.strip()
    if body.startswith("```"):
        body = re.sub(r"^\s*```(?:json)?\s*\n|\n```\s*$", "", body, flags=re.I)
    doc = json.loads(body)
    check(isinstance(doc, dict) and set(doc) == {"ranking", "assessments", "rationale"}, "invalid ballot fields")
    ranking = doc["ranking"]
    check(isinstance(ranking, list) and all(isinstance(tier, list) and tier for tier in ranking),
          "invalid ranking groups")
    check(sorted(alias for tier in ranking for alias in tier) == sorted(eligible), "ranking aliases differ")
    check(isinstance(doc["assessments"], dict) and set(doc["assessments"]) == set(eligible),
          "assessment aliases differ")
    check(usable_text(doc["rationale"]), "invalid comparative rationale")
    for alias, judgment in doc["assessments"].items():
        check(isinstance(judgment, dict) and set(judgment) == {"reason", "citations"}
              and usable_text(judgment["reason"]), "invalid assessment")
        cites = judgment["citations"]
        check(isinstance(cites, list) and cites, "missing code citation")
        source = materials / alias / "after"
        files = file_map(source)
        for cite in cites:
            check(isinstance(cite, dict) and set(cite) in ({"path", "quote"}, {"path", "quote", "line"}),
                  "invalid code citation")
            rel, quote = cite["path"], cite["quote"]
            check(isinstance(rel, str) and rel in files and isinstance(quote, str) and "\n" not in quote
                  and re.search(r"\w{2,}", quote), "invalid citation path or text")
            lines = (source / rel).read_text(encoding="utf8").splitlines()
            matches = [i for i, line in enumerate(lines, 1) if quote in line]
            if "line" in cite:
                check(type(cite["line"]) is int and cite["line"] in matches, "citation disagrees with code")
            else:
                check(len(matches) == 1, "citation does not identify a unique code line")
                cite["line"] = matches[0]
    return doc


def ballot_for(private):
    materials = private / "materials"
    eligible = [alias for alias, outcome in capture.read(materials / "outcomes.json").items() if outcome["eligible"]]
    ballot = dict(eligible=eligible, materials_sha256=fingerprint(file_map(materials)),
                  rubric_sha256=capture.sha(RUBRIC))
    if len(eligible) < 2:
        return dict(ballot, status="skipped", reason="Fewer than two eligible patches.")
    raw = private / "raw"
    response = raw / "response.txt"
    if response.exists():
        ballot["raw_response_sha256"] = capture.sha(response)
    if not (private / "host.json").is_file():
        return dict(ballot, status="failed", reason="Interrupted blind judging attempt.")
    result = capture.read(private / "host.json")
    if result["status"] != "captured":
        reason = "Judge session timed out." if result["error"] == "phase timeout" else "Judge session failed."
        return dict(ballot, status="failed", reason=reason)
    if (result.get("model_observed"), result.get("effective_effort")) != (host.MODEL, host.EFFORT):
        return dict(ballot, status="failed", reason="Host did not confirm the adjudicator settings.")
    try:
        verdict = validated(response.read_text(encoding="utf8"), eligible, materials)
    except (ValueError, TypeError, KeyError, OSError):
        return dict(ballot, status="failed", reason="The submitted ballot did not validate.")
    return dict(ballot, status="captured", **verdict)


def judge_block(series, case, number, config):
    private = series / "private/judges" / case / number
    public = series / "ballots" / case / number
    public.mkdir(exist_ok=True)
    private.mkdir(parents=True, exist_ok=True)
    ballot = public / "ballot.json"
    if ballot.exists():
        check(capture.read(ballot) == ballot_for(private), "sealed ballot disagrees with its evidence")
        return
    if not (private / "attempt.json").exists():
        # An interrupted preparation has made no model call; an attempted invocation always has a marker.
        with tempfile.TemporaryDirectory(prefix="anonymous-packet-", dir=private) as tmp:
            materials = Path(tmp) / "materials"
            bindings = materialize(series, case, number, materials, config)
            if (private / "materials").exists():
                check(file_map(private / "materials") == file_map(materials), "previous packet changed")
            else:
                materials.rename(private / "materials")
            binding = {"inputs": bindings, "protocol_sha256": capture.sha(series / "protocol.json"),
                       "source_sha256": fingerprint(file_map(FIXTURES[case])),
                       "rubric_sha256": capture.sha(RUBRIC),
                       "materials_sha256": fingerprint(file_map(private / "materials"))}
            save(private / "binding.json", binding)
        outcomes = capture.read(private / "materials/outcomes.json")
        if sum(row["eligible"] for row in outcomes.values()) >= 2:
            with tempfile.TemporaryDirectory(prefix="anonymous-comparison-") as tmp:
                area = Path(tmp).resolve()
                work, resources, scratch = (area / s for s in ("repo", "resources", "scratch"))
                capture.copy_source(FIXTURES[case], work)
                capture.git(work, "init", "--template=", "-q")
                shutil.copytree(private / "materials", resources)
                for item in resources.rglob("*"):
                    os.utime(item, (946684800, 946684800))
                scratch.mkdir()
                save(private / "attempt.json", {"budget_seconds": 600})
                raw = private / "raw"
                try:
                    result = host.invoke(work, resources, scratch, raw, RUBRIC.read_text(encoding="utf8"),
                                         "grade", time.monotonic() + 600)
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    result = {"status": "failed", "error": str(exc)}
                save(private / "host.json", result)
    save(ballot, ballot_for(private))


def verify_case(series, case):
    series = Path(series).resolve()
    config = settings(series)
    public = series / "ballots" / case
    hashes = {}
    for i in range(1, 7):
        number = f"{i:02d}"
        private = series / "private/judges" / case / number
        binding = capture.read(private / "binding.json")
        materials = private / "materials"
        check(binding["protocol_sha256"] == capture.sha(series / "protocol.json")
              and binding["source_sha256"] == fingerprint(file_map(FIXTURES[case]))
              and binding["rubric_sha256"] == capture.sha(RUBRIC)
              and binding["materials_sha256"] == fingerprint(file_map(materials)), "changed blind packet")
        with tempfile.TemporaryDirectory(prefix="anonymous-replay-") as tmp:
            rebuilt = Path(tmp) / "materials"
            check(materialize(series, case, number, rebuilt, config) == binding["inputs"]
                  and file_map(rebuilt) == file_map(materials), "packet differs from the sealed submissions")
        ballot = public / number / "ballot.json"
        check(capture.read(ballot) == ballot_for(private), "ballot no longer matches judge output")
        hashes[number] = capture.sha(ballot)
    expected = {"protocol_sha256": capture.sha(series / "protocol.json"), "ballots": hashes}
    check(capture.read(public / "seal.json") == expected, "ballot seal mismatch")
    return expected


def judge_case(series, case):
    series = Path(series).resolve()
    config = settings(series)
    numbers = [f"{i:02d}" for i in range(1, 7)]
    for number in numbers:
        for arm in "ABC":
            check((series / case / f"block-{number}-{arm}/run.json").is_file(), "case implementations incomplete")
    public = series / "ballots" / case
    public.mkdir(parents=True, exist_ok=True)
    private = series / "private/judges" / case
    private.mkdir(parents=True, exist_ok=True)
    with (private / "judge.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        seal = public / "seal.json"
        if not seal.exists():
            for number in numbers:
                judge_block(series, case, number, config)
                print(case, number, capture.read(public / number / "ballot.json")["status"], flush=True)
            save(seal, {"protocol_sha256": capture.sha(series / "protocol.json"),
                        "ballots": {n: capture.sha(public / n / "ballot.json") for n in numbers}})
        verify_case(series, case)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", type=Path)
    parser.add_argument("case", choices=("diagram", "receipt"))
    args = parser.parse_args()
    judge_case(args.series, args.case)
