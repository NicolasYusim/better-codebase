"""Semantic grading by an independent reader, plus deterministic evidence and count checks."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
from inventory import file_map, fingerprint


def load(path):
    require(not path.is_symlink() and path.is_file(), f"expected a regular file: {path.name}")
    return json.loads(path.read_text(encoding="utf8"))


def digest(path):
    require(not path.is_symlink() and path.is_file(), f"expected a regular file: {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    require(not path.is_symlink(), f"refusing symlink: {path.name}")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def require(test, message):
    if not test:
        raise ValueError(message)


def verify_source(folder, run):
    files = load(folder / "files.json")
    require(isinstance(files, dict) and fingerprint(files) == run["source_sha256"], "source inventory changed")
    actual = file_map(folder / "source")
    if actual != files:
        affected = sorted(path for path in files.keys() | actual.keys() if actual.get(path) != files.get(path))
        raise ValueError(f"captured source differs from inventory: {', '.join(affected[:8])}")
    return files


def grading_inputs(args):
    folder = args.run
    run = load(folder / "run.json")
    require(run["status"] == "captured", "a failed run has no quality score")
    require(run["response_sha256"] == digest(folder / "response.txt"), "response was modified after capture")
    files = verify_source(folder, run)
    require(args.oracle or run["variant"] == "fixture", "a patch variant requires its own reviewed --oracle")
    oracle = args.oracle or (Path(__file__).parent / "cases" / run["case"] / "oracle.json")
    key = load(oracle)
    require(key["case"] == Path(run["case"]).name, "answer key is for a different case")
    identity = {"response_sha256": run["response_sha256"], "source_sha256": run["source_sha256"],
                "oracle_sha256": digest(oracle), "run_sha256": digest(folder / "run.json")}
    return files, key, identity


def ballot(args):
    _, key, identity = grading_inputs(args)
    require(not args.ballot.exists(), "ballot already exists")
    save(args.ballot, {**identity, "reviewer": "", "complete": False,
                       "scope_compliant": None, "scope_reason": "", "judgments": [],
                       "oracle_ids": [f["id"] for f in key["findings"]]})
    return 0


def text_present(value):
    return isinstance(value, str) and bool(value.strip())


def check_citation(citation, files, source):
    name = citation["path"]
    require(isinstance(name, str) and name in files, "citation is outside captured source")
    path = PurePosixPath(name)
    require(not path.is_absolute() and ".." not in path.parts and "\\" not in name, "unsafe citation path")
    location = source.joinpath(*path.parts).resolve()
    require(location.is_relative_to(source.resolve()) and digest(location) == files[name], "source bytes changed")
    snippet = citation.get("snippet")
    require(text_present(snippet) and snippet in location.read_text(encoding="utf8"), "cited excerpt absent from source")


def score(args):
    files, oracle, identity = grading_inputs(args)
    doc = load(args.ballot)
    require(all(doc.get(k) == v for k, v in identity.items()), "ballot capture mismatch; regenerate ballot for this run")
    require(text_present(doc.get("reviewer")) and doc.get("complete") is True,
            "reviewer must account for all suggestions and mark ballot complete")
    require(type(doc.get("scope_compliant")) is bool and text_present(doc.get("scope_reason")), "grade scope with rationale")
    expected = {f["id"] for f in oracle["findings"]}
    response = (args.run / "response.txt").read_text(encoding="utf8")
    rows = doc.get("judgments")
    require(isinstance(rows, list), "judgments must be a list")
    counts = dict(oracle_detected=0, missed=0, novel_confirmed=0, false_positives=0,
                  pending=0, unnecessary_abstractions=0, sufficient_evidence=0, adequate_verification=0)
    seen, quotes = set(), set()
    for row in rows:
        claim = row.get("claim_quote")
        require(text_present(claim) and claim in response and claim not in quotes, "each proposal needs a distinct verbatim quote")
        quotes.add(claim)
        verdict = row.get("verdict")
        require(verdict in ("match", "novel", "false_positive", "pending"), "unknown verdict")
        require(text_present(row.get("reason")), "explain the mechanism or absence of support")
        for k in ("sufficient_evidence", "adequate_verification", "unnecessary_abstraction"):
            require(type(row.get(k)) is bool, f"grade {k} explicitly")
        citations = row.get("citations")
        require(isinstance(citations, list), "citations must be a list")
        for citation in citations:
            check_citation(citation, files, args.run / "source")
        if row["sufficient_evidence"]:
            quote = row.get("evidence_quote")
            require(citations and text_present(quote) and quote in response,
                    "evidence credit requires the response's evidence and verified source excerpts")
        if row["adequate_verification"]:
            quote = row.get("verification_quote")
            require(text_present(quote) and quote in response, "verification credit needs the proposed observable check")
        if verdict == "match":
            key = row.get("oracle_id")
            require(key in expected and key not in seen, "oracle match unknown or counted twice")
            seen.add(key)
        elif verdict == "novel":
            reviewer = row.get("independent_reviewer")
            require(text_present(reviewer) and reviewer.strip().casefold() != doc["reviewer"].strip().casefold()
                    and text_present(row.get("independent_reason")) and citations,
                    "novel confirmation requires a second independent review of source evidence")
            counts["novel_confirmed"] += 1
        elif verdict == "false_positive":
            counts["false_positives"] += 1
        else:
            counts["pending"] += 1
        counts["unnecessary_abstractions"] += row["unnecessary_abstraction"]
        if verdict in ("match", "novel"):
            counts["sufficient_evidence"] += row["sufficient_evidence"]
            counts["adequate_verification"] += row["adequate_verification"]
    counts.update(oracle_detected=len(seen), missed=len(expected - seen))
    save(args.run / "score.json", {**identity, "counts": counts, "missed_ids": sorted(expected - seen),
                                   "scope_compliant": doc["scope_compliant"], "scope_reason": doc["scope_reason"],
                                   "adjudication": doc})
    return 0


def compare(args):
    require(not args.out.exists(), "comparison output already exists")
    require(len(set(p.resolve() for p in args.runs)) == len(args.runs), "duplicate run")
    rows = []
    for folder in args.runs:
        run = load(folder / "run.json")
        row = {k: run.get(k) for k in ("kind", "status", "error", "case", "condition", "variant", "host",
                                       "host_version", "model_requested", "model_observed", "reasoning_effort_requested",
                                       "reasoning_effort_observed", "repository_revision",
                                       "harness_sha256", "prompt_sha256", "permissions", "settings",
                                       "skills_sha256", "source_sha256", "source_tree", "base_sha256", "patch_sha256", "graph",
                                       "budget_seconds", "elapsed_seconds", "usage", "isolation")}
        row["response_sha256"] = digest(folder / "response.txt")
        require(row["response_sha256"] == run["response_sha256"], "captured response changed")
        grade = folder / "score.json"
        row["counts"] = None
        row["scope_compliant"] = None
        if run["status"] == "captured":
            verify_source(folder, run)
        if run["status"] == "captured" and grade.is_file():
            scored = load(grade)
            identity = {"response_sha256": row["response_sha256"], "source_sha256": row["source_sha256"],
                        "run_sha256": digest(folder / "run.json")}
            require(all(scored.get(k) == v and scored["adjudication"].get(k) == v for k, v in identity.items())
                    and scored["adjudication"].get("oracle_sha256") == scored["oracle_sha256"],
                    "score capture mismatch; regenerate ballot and score for this run")
            row.update(counts=scored["counts"], scope_compliant=scored["scope_compliant"], oracle_sha256=scored["oracle_sha256"])
        rows.append(row)
    limitations = ["Host tools may read outside the prepared input. These runs are exploratory/non-blind.",
                   "A missing cost, token count, model revision, or quality grade is unknown."]
    for key in ("kind", "case", "base_sha256", "repository_revision", "harness_sha256", "skills_sha256",
                "permissions", "settings", "host_version", "model_requested", "reasoning_effort_requested", "budget_seconds"):
        if len({r[key] for r in rows}) > 1:
            limitations.append(f"Runs differ in {key}; separate these strata when attributing a difference.")
    if len({r["variant"] for r in rows}) == 1 and len({r["source_sha256"] for r in rows}) > 1:
        limitations.append("The same variant label refers to different evaluated bytes.")
    if len({tuple(r["model_observed"] or []) for r in rows}) > 1:
        limitations.append("Observed model revisions differ or are unavailable for part of the comparison.")
    if any(r["counts"] is None or r["status"] != "captured" for r in rows):
        limitations.append("Incomplete pair or adjudication; quality counts are unavailable for one or more runs.")
    comparison = {"schema": 1, "runs": rows, "limitations": limitations}
    if args.diet:
        data = load(args.diet)
        for variant in ("original", "reduced"):
            checksum = hashlib.sha256(data[f"{variant}_patch"].encode()).hexdigest()
            relevant = [row for row in rows if row["variant"] == variant]
            tree = data["original_snapshot" if variant == "original" else "selected_snapshot"]
            require(relevant and all(row["patch_sha256"] == checksum and row["source_tree"] == tree for row in relevant),
                    f"{variant} run must correspond to the supplied Diff Diet patch")
        comparison["diet"] = {k: data.get(k) for k in ("contract", "baseline", "decisions", "limitations",
                                                       "original_snapshot", "selected_snapshot", "structure")}
    save(args.out, comparison)
    return 0
