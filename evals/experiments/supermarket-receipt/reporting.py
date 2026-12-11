"""Grade verified submissions in fresh sessions and summarize every planned trajectory."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
EVALS = HERE.parents[1]
sys.path.insert(0, str(EVALS))
from inventory import IGNORE, file_map, fingerprint
from scoring import check_citation, digest, load, require, save, text_present

PHASES = ("review", "refactor", "followup")
ORACLE = EVALS / "cases/refactoring/supermarket-receipt/oracle.json"
RUBRIC = HERE / "prompts/grader.md"
VERDICTS = ("matches", "misses", "novel", "false_positives", "pending")
RATINGS = ("supported", "mixed", "unsupported", "unavailable")


def passed(result):
    return result["status"] == "captured" and result.get("accepted") is True


def protocol_for(out):
    protocol = load(out / "protocol.json")
    require(fingerprint(protocol["inputs"]) == protocol["implementation_sha256"], "invalid frozen input manifest")
    require(fingerprint(file_map(out / "preflight")) == protocol["preflight_sha256"], "preflight capture changed")
    require(protocol["orders"] == ["ABC", "ACB", "BAC", "BCA", "CAB", "CBA"], "unknown series order")
    require(protocol["model"] == "gpt-6.2-sol" and protocol["effort"] == "medium", "unexpected treatment model or effort")
    return protocol


def trajectories(out):
    from capture import verify
    protocol = protocol_for(out)
    protocol_hash = digest(out / "protocol.json")
    for index, order in enumerate(protocol["orders"], 1):
        for condition in order:
            name = f"block-{index:02d}-{condition}"
            phases, hashes = {}, {}
            for phase in PHASES:
                directory = out / name / phase
                if (directory / "run.json").exists():
                    record = verify(directory)
                    require((record.get("run_id"), record.get("condition"), record.get("phase"), record.get("protocol_sha256"))
                            == (name, condition, phase, protocol_hash), "phase manifest belongs to a different run")
                    if record["status"] != "skipped":
                        require(record.get("kind") == "live-cli", "only live CLI captures belong in the series")
                    if record["status"] == "captured":
                        require(record["model_observed"] == protocol["model"] and record["effective_effort"] == protocol["effort"],
                                "captured phase lacks required observed model/effort")
                    phases[phase] = record
                    hashes[phase] = digest(directory / "run.json")
                else:
                    phases[phase] = {"status": "not-run", "error": "No phase capture."}
            review, refactor, followup = (phases[p] for p in PHASES)
            for result in (review, refactor, followup):
                require(result["status"] in ("captured", "failed", "unavailable", "skipped", "not-run"), "unknown phase status")
            if review.get("source_sha256"):
                require(review["source_sha256"] == protocol["source"]["source_sha256"], f"{name} initial source mismatch")
            if review.get("before_tree"):
                require(review["before_tree"] == protocol["source"]["tree"], f"{name} initial tree mismatch")
            if refactor.get("before_tree"):
                require(review.get("after_tree") == refactor["before_tree"], f"{name} refactor tree mismatch")
            if followup.get("before_tree"):
                require(refactor.get("after_tree") == followup["before_tree"], f"{name} follow-up tree mismatch")
            if refactor.get("source_sha256"):
                require(review["status"] == "captured" and review.get("accepted") is not False and
                        review.get("source_sha256") == refactor["source_sha256"], f"{name} review/refactor input mismatch")
                if refactor.get("review_response_sha256") or refactor["status"] == "captured":
                    require(refactor.get("review_response_sha256") == digest(out / name / "review/response.txt"),
                            "refactoring belongs to a different review response")
            if followup.get("source_sha256"):
                require(passed(refactor) and refactor.get("after_sha256") == followup["source_sha256"],
                        f"{name} follow-up did not start from an accepted refactor")
            yield name, condition, phases, hashes


def scrub(text):
    # Preserve source names and mechanisms while removing explicit identifiers from transcripts.
    text = re.sub(r"\bblock-\d+-[ABC]\b|\bcondition\s+[ABC]\b", "[condition]", text, flags=re.I)
    text = re.sub(r"(?i)\bbetter[- ]codebase\b|\bskill-graph\b|(?<!\w)--graph[ =]+(?:off|build)\b", "[workflow]", text)
    return re.sub(r"(?:/Users/|/home/)[^/\s]+/", "~/", text)


def validated_grade(answer, review, before, after, oracle_ids, refactor_completed):
    if answer.strip().startswith("```"):
        answer = re.sub(r"^\s*```(?:json)?\s*\n|\n```\s*$", "", answer, flags=re.I)
    doc = json.loads(answer)
    require(isinstance(doc, dict) and isinstance(doc.get("review"), dict), "missing review assessment")
    rows, matched, quotes = doc["review"], set(), set()
    files = file_map(before)
    for verdict in VERDICTS:
        require(isinstance(rows.get(verdict), list), f"invalid grade field {verdict}")
        if verdict == "misses":
            continue
        for claim in rows[verdict]:
            require(isinstance(claim, dict) and text_present(claim.get("reason")), "missing claim reason")
            quote = claim.get("quote")
            require(text_present(quote) and quote in review and quote not in quotes, "unverified or repeated review quote")
            quotes.add(quote)
            citations = claim.get("citations")
            require(isinstance(citations, list) and (citations or verdict == "pending"), "missing source citation")
            for citation in citations:
                check_citation(citation, files, before)
            if verdict == "matches":
                key = claim.get("id")
                require(key in oracle_ids and key not in matched, "invalid or duplicate oracle ID")
                matched.add(key)
    require(sorted(rows["misses"]) == sorted(oracle_ids - matched), "inconsistent oracle misses")
    architecture = doc.get("architecture")
    require(isinstance(architecture, dict), "missing architecture judgments")
    files = file_map(after) if after.is_dir() else {}
    for key in ("locality", "state_dependencies", "concepts", "verification", "explanation", "report_usability"):
        is_code = key not in ("explanation", "report_usability")
        entry = (architecture if is_code else doc).get(key)
        require(isinstance(entry, dict) and entry.get("rating") in RATINGS and text_present(entry.get("reason")),
                f"missing {key} grade or reason")
        if is_code:
            require(refactor_completed or entry["rating"] == "unavailable", "graded incomplete refactoring as completed")
            citations = entry.get("citations")
            require(isinstance(citations, list) and (citations or entry["rating"] == "unavailable"),
                    "missing architecture evidence")
            for citation in citations:
                check_citation(citation, files, after)
    return doc


def grade(out):
    from host import invoke
    from harness import fixture_git_env
    out = Path(out).resolve()
    runs = list(trajectories(out))
    require(all(record["status"] != "not-run" for _, _, phases, _ in runs for record in phases.values()),
            "finish the scheduled series before grading")
    from run import check_freeze
    check_freeze(out)
    oracle_ids = {entry["id"] for entry in load(ORACLE)["findings"]}
    failures = 0
    for name, _, phases, hashes in runs:
        if phases["review"]["status"] != "captured":
            continue
        folder = out / name
        target = folder / "grading"
        # A failed or interrupted grading attempt is retained and is never silently retried.
        if target.exists():
            require((target / "grade.json").is_file(), f"incomplete grading attempt in {target}")
            failures += checked_grade(folder, hashes)["status"] != "captured"
            continue
        target.mkdir()
        with tempfile.TemporaryDirectory(prefix="receipt-grader-") as tmp:
            root = Path(tmp).resolve()
            work, resources, scratch = (root / n for n in ("repo", "resources", "scratch"))
            shutil.copytree(folder / "review/source", work, ignore=IGNORE)
            subprocess.run(["git", "init", "-q", "--template="], cwd=work, env=fixture_git_env(), check=True)
            resources.mkdir()
            scratch.mkdir()
            review = scrub((folder / "review/response.txt").read_text(encoding="utf8"))
            (resources / "review.txt").write_text(review, encoding="utf8")
            shutil.copyfile(ORACLE, resources / "oracle.json")
            for filename in ("after", "response.txt", "change.patch"):
                source = folder / "refactor" / filename
                if source.is_dir():
                    shutil.copytree(source, resources / "after", ignore=IGNORE)
                elif source.is_file() and filename == "response.txt":
                    (resources / "refactor.txt").write_text(scrub(source.read_text(encoding="utf8")), encoding="utf8")
                elif source.is_file():
                    shutil.copyfile(source, resources / filename)
            outcome = {p: {k: r.get(k) for k in ("status", "accepted")} for p, r in phases.items()}
            for p in PHASES:
                checks = folder / p / "acceptance.json"
                if checks.is_file():
                    outcome[p]["checks"] = json.loads(scrub(checks.read_text(encoding="utf8")))
            save(resources / "outcome.json", outcome)
            shutil.copytree(resources, target / "materials")
            rubric = RUBRIC.read_text(encoding="utf8")
            t = time.monotonic()
            try:
                result = invoke(work, resources, scratch, target, rubric, "grade", t + 300)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                result = dict(status="failed", error=str(exc), model_seconds=None, usage=[], cost_usd=None)
                (target / "response.txt").touch(exist_ok=True)
                (target / "prompt.txt").write_text(rubric, encoding="utf8")
            result.update(elapsed_seconds=round(time.monotonic() - t, 4), phase_manifests=hashes,
                          rubric_sha256=digest(RUBRIC), materials_sha256=fingerprint(file_map(target / "materials")),
                          method="single automated grader, fresh Sol medium session; recognizable content may identify treatments")
            if result["status"] == "captured":
                try:
                    result["judgments"] = validated_grade((target / "response.txt").read_text(encoding="utf8"),
                            review, work, resources / "after", oracle_ids, phases["refactor"]["status"] == "captured")
                except (KeyError, TypeError, ValueError, OSError) as exc:
                    result.update(status="failed", error=f"invalid grading response: {exc}")
            result["response_sha256"] = digest(target / "response.txt")
            save(target / "grade.json", result)
            failures += result["status"] != "captured"
    return int(bool(failures))


def checked_grade(folder, hashes):
    target = folder / "grading"
    if not (target / "grade.json").exists():
        return None
    result = load(target / "grade.json")
    require(result["phase_manifests"] == hashes and result["rubric_sha256"] == digest(target / "prompt.txt")
            and result["response_sha256"] == digest(target / "response.txt")
            and result["materials_sha256"] == fingerprint(file_map(target / "materials")), "grading capture changed")
    if result["status"] == "captured":
        materials = target / "materials"
        doc = validated_grade((target / "response.txt").read_text(encoding="utf8"),
                              (materials / "review.txt").read_text(encoding="utf8"), folder / "review/source",
                              materials / "after", {f["id"] for f in load(materials / "oracle.json")["findings"]},
                              load(materials / "outcome.json")["refactor"]["status"] == "captured")
        require(doc == result["judgments"], "saved judgments differ from grader response")
    return result


def spread(values):
    values = [v for v in values if isinstance(v, (int, float))]
    return {"n": len(values), "median": statistics.median(values), "min": min(values), "max": max(values)} if values else {
        "n": 0, "median": None, "min": None, "max": None}


def expenses(records):
    started = [r for r in records if r["status"] not in ("skipped", "not-run", "unavailable")]
    def measure(sample):
        return {"known_sum": sum(sample) if sample else None, "reported": len(sample), "attempts": len(started),
                "total": sum(sample) if started and len(sample) == len(started) else None}
    def token_count(record, name):
        usage = record.get("usage")
        if usage and all(isinstance(u, dict) and type(u.get(name)) is int for u in usage):
            return sum(u[name] for u in usage)
        return None
    result = {}
    for key in ("model_seconds", "elapsed_seconds", "cost_usd", "input_tokens", "output_tokens", "cached_input_tokens"):
        values = [token_count(r, key) if key.endswith("_tokens") else r.get(key) for r in started]
        result[key] = measure([v for v in values if type(v) in (int, float)])
    # A failed turn may end between usage samples. A cumulative sample overlaps
    # terminal events; take the larger observation for each attempt, never add both.
    for key in ("input_tokens", "output_tokens"):
        observations = []
        for record in started:
            complete = token_count(record, key)
            partial = (record.get("partial_usage") or {}).get(key)
            values = [v for v in (complete, partial) if type(v) is int]
            if values:
                observations.append(max(values))
        result[key]["observed_lower_bound"] = sum(observations) if observations else None
    return result


def metrics(rows):
    selected = [r["phases"] for r in rows]
    refactored = [p for p in selected if passed(p["refactor"])]
    joint = [p for p in refactored if passed(p["followup"])]
    all_phases = [p for phases in selected for p in phases.values()]
    grades = [r["grading"] for r in rows if r["grading"] is not None]
    graded = [g for g in grades if g["status"] == "captured"]
    counts = {v: sum(len(g["judgments"]["review"][v]) for g in graded) for v in VERDICTS} if graded else None
    return {"planned": len(rows),
            "started": sum(p["review"]["status"] in ("failed", "captured") for p in selected),
            "all_phases_captured": sum(all(p[s]["status"] == "captured" for s in PHASES) for p in selected),
            "review_captured": sum(p["review"]["status"] == "captured" for p in selected),
            "refactor_captured": sum(p["refactor"]["status"] == "captured" for p in selected),
            "refactor_passed": len(refactored), "joint_passed": len(joint),
            "followup_eligible": len(refactored), "followup_passed": len(joint),
            "refactor_gate_failures": sum(p["refactor"]["status"] == "captured" and p["refactor"].get("accepted") is False for p in selected),
            "followup_gate_failures": sum(p["followup"]["status"] == "captured" and p["followup"].get("accepted") is False for p in selected),
            "phase_statuses": {s: {k: sum(p[s]["status"] == k for p in selected)
                                    for k in sorted({p[s]["status"] for p in selected})} for s in PHASES},
            "latency_seconds": {s: spread(p[s].get("elapsed_seconds") for p in selected
                                         if p[s]["status"] in ("captured", "failed")) for s in PHASES},
            "eligible_followup_latency_seconds": spread(p["followup"].get("elapsed_seconds") for p in refactored
                                                   if p["followup"]["status"] in ("captured", "failed")),
            "expense": expenses(all_phases),
            "failed_phase_expense": expenses([r for r in all_phases if r["status"] == "failed" or r.get("accepted") is False]),
            "grading_attempts": len(grades), "reviews_graded": len(graded), "review_claims": counts,
            "grading_expense": expenses(grades)}


def aggregate(out):
    out = Path(out).resolve()
    rows = []
    for name, condition, phases, hashes in trajectories(out):
        grade_result = checked_grade(out / name, hashes)
        links = {p: f"{name}/{p}/run.json" for p in hashes}
        changes = {}
        for phase, record in phases.items():
            directory = out / name / phase
            if (directory / "acceptance.json").is_file():
                links[phase + "_checks"] = f"{name}/{phase}/acceptance.json"
            if (directory / "change.patch").is_file():
                links[phase + "_patch"] = f"{name}/{phase}/change.patch"
                if record.get("source_sha256") and record.get("after_sha256"):
                    before, after = (file_map(directory / s) for s in ("source", "after"))
                    changes[phase] = {"added": sorted(after.keys() - before.keys()), "removed": sorted(before.keys() - after.keys()),
                                      "changed": sorted(k for k in before.keys() & after.keys() if before[k] != after[k])}
        if grade_result:
            links["grading"] = f"{name}/grading/grade.json"
        rows.append({"id": name, "condition": condition, "phases": phases, "grading": grade_result,
                     "files_changed": changes, "artifacts": links})
    conditions = {c: metrics([r for r in rows if r["condition"] == c]) for c in "ABC"}
    result = {"protocol_sha256": digest(out / "protocol.json"), "conditions": conditions, "trajectories": rows,
              "showcase": [r["id"] for r in rows if r["id"].startswith("block-01-")],
              "limitations": ["One small Python kata and six repeated orders measure variability on this material.",
                              "Each refactor receives its own condition's review. Follow-up outcomes are conditional on acceptance.",
                              "Grading is automated and treatment clues can survive anonymization. The oracle is deliberately limited.",
                              "Null expense means unreported or unavailable. Failed attempts with reported usage are included."]}
    save(out / "summary.json", result)
    (out / "report.md").write_text(markdown(result), encoding="utf8")
    return 0


def markdown(data):
    lines = ["# Supermarket Receipt results", "", "[Machine-readable evidence and full phase metadata](summary.json) · [Frozen protocol](protocol.json)", "",
             "| Condition | Started / planned | Review captured | Refactor passed / planned | Joint passed / planned | Follow-up passed / eligible | Eligible follow-up seconds, median [min, max] | Tokens in / out | Cost (USD) |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    def number(value):
        return "—" if value is None else str(round(value, 3))
    for condition, m in data["conditions"].items():
        e = m["expense"]
        timing = m["eligible_followup_latency_seconds"]
        latency = f"{number(timing['median'])} [{number(timing['min'])}, {number(timing['max'])}]" if timing["n"] else "—"
        lines.append(f"| {condition} | {m['started']}/{m['planned']} | {m['review_captured']} | "
                     f"{m['refactor_passed']}/{m['planned']} | {m['joint_passed']}/{m['planned']} | "
                     f"{m['followup_passed']}/{m['followup_eligible']} | {latency} | "
                     f"{number(e['input_tokens']['total'])} / {number(e['output_tokens']['total'])} | {number(e['cost_usd']['total'])} |")
    lines.extend(["", "A is ordinary review. B adds Better Codebase with graph off. C also provides the structural graph. "
                  "Dashes indicate unavailable measurements. Raw known subtotals, grading expense and failures appear in the JSON.", "",
                  "## Contracts and review quality", "",
                  "| Condition | Captured refactors failing gates | Captured follow-ups failing gates | Reviews graded | Oracle matches / misses | Novel / false positives / pending |",
                  "|---|---:|---:|---:|---:|---:|"])
    for condition, m in data["conditions"].items():
        claims = m["review_claims"] or {}
        labels = [number(claims.get(k)) for k in VERDICTS]
        lines.append(f"| {condition} | {m['refactor_gate_failures']} | {m['followup_gate_failures']} | "
                     f"{m['reviews_graded']}/{m['review_captured']} | {' / '.join(labels[:2])} | {' / '.join(labels[2:])} |")
    lines.extend(["", "The individual grading records link verbatim claims, source excerpts and architecture judgments. "
                  "The gate failure columns count completed submissions that failed mandatory acceptance.", "",
                  "## Comparisons", ""])
    for a, b, label in (("A", "B", "Workflow without a graph"), ("B", "C", "Additional graph access"), ("A", "C", "Combined workflow")):
        x, y = (data["conditions"][c] for c in (a, b))
        if x["started"] != x["planned"] or y["started"] != y["planned"]:
            detail = "The planned pair of series is incomplete. There is no complete treatment comparison."
        else:
            detail = (f"Refactoring gates passed {x['refactor_passed']}/{x['planned']} and {y['refactor_passed']}/{y['planned']}. "
                      f"joint successes were {x['joint_passed']}/{x['planned']} and {y['joint_passed']}/{y['planned']}, respectively.")
        lines.append(f"- **{a} vs {b}.** {label}. {detail}")
    lines.extend(["", "## Individual trajectories", "", "| Run | Review | Refactor | HTML follow-up | Grading |",
                  "|---|---|---|---|---|"])
    for row in data["trajectories"]:
        cells = []
        for phase, record in row["phases"].items():
            label = record["status"]
            if record.get("accepted") is not None:
                label += " / gates " + ("passed" if record["accepted"] else "failed")
            if phase in row["artifacts"]:
                label = f"[{label}]({row['artifacts'][phase]})"
            if record.get("error"):
                label += " · " + str(record["error"]).replace("|", " / ").replace("\n", " ")[:160]
            cells.append(label)
        g = row["grading"]
        cells.append(f"[{g['status']}]({row['artifacts']['grading']})" if g else "not graded")
        lines.append("| " + " | ".join([row["id"], *cells]) + " |")
    lines.extend(["", "## First block, selected before outcomes", ""])
    for row in data["trajectories"]:
        if row["id"] in data["showcase"]:
            patch = row["artifacts"].get("refactor_patch")
            changes = row["files_changed"].get("refactor")
            description = ", ".join(f"{k}: {', '.join(v)}" for k, v in (changes or {}).items() if v)
            label = f"[Review before and after]({patch}). {description or 'No changed file bytes.'}" if patch else "No captured refactoring patch."
            if row["artifacts"].get("refactor_patch_index"):
                label = "The captured before/after patch is indexed in the [private artifact inventory](raw-index.json)."
            if row["grading"] and row["grading"].get("judgments"):
                locality = row["grading"]["judgments"]["architecture"]["locality"]
                label += f" The automated grader rated business-rule locality {locality['rating']}. {locality['reason']}"
            lines.append(f"- **{row['id']}**. {label}")
    lines.extend(["", "## Interpretation", "", *("- " + l for l in data["limitations"]), ""])
    return "\n".join(lines)


def public_phase(record):
    """Project controlled protocol fields. Free-form responses and host diagnostics remain private."""
    fields = ("elapsed_seconds", "execution_seconds", "model_seconds", "cost_usd", "budget_seconds")
    result = {k: record.get(k) if type(record.get(k)) in (float, int) else None for k in fields}
    result.update(status=record["status"], accepted=record.get("accepted") if type(record.get("accepted")) is bool else None)
    for k in ("source_sha256", "after_sha256", "patch_sha256", "before_tree", "after_tree"):
        value = record.get(k)
        if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value):
            result[k] = value
    if record.get("error"):
        reason = {
            "skipped": "Upstream phase did not meet its gate.", "not-run": "No phase capture.",
            "captured": "Mandatory acceptance failed.", "failed": "See private capture for host or verification diagnostic.",
            "unavailable": "Required host or treatment unavailable."
        }
        result["error"] = reason[record["status"]]
    result["usage"] = [{k: v for k, v in row.items() if k in ("input_tokens", "cached_input_tokens", "output_tokens",
                       "reasoning_output_tokens", "cache_write_input_tokens") and type(v) is int}
                       for row in record.get("usage", []) if isinstance(row, dict)]
    partial = record.get("partial_usage")
    if isinstance(partial, dict):
        result["partial_usage"] = {k: partial[k] for k in ("input_tokens", "output_tokens", "cached_input_tokens")
                                   if type(partial.get(k)) is int}
    graph = record.get("graph")
    if isinstance(graph, dict):
        result["graph"] = {k: graph.get(k) if type(graph.get(k)) in (float, int) else None
                           for k in ("cold_build_seconds", "preparation_seconds", "query_seconds", "refresh_seconds")}
        result["graph"].update(mode=graph.get("mode") if graph.get("mode") in ("off", "build") else None,
                               extracted_inputs=len((graph.get("coverage") or {}).get("extracted_inputs", [])),
                               recorded_participant_commands=len(graph.get("participant_commands", [])))
    return result


def public_grade(record):
    if record is None:
        return None
    result = public_phase(record)
    if record["status"] == "captured":
        judgments = record["judgments"]
        result["review_counts"] = {v: len(judgments["review"][v]) for v in VERDICTS}
        result["ratings"] = {k: judgments["architecture"][k]["rating"]
                             for k in ("locality", "concepts", "state_dependencies", "verification")}
        result["ratings"].update({k: judgments[k]["rating"] for k in ("explanation", "report_usability")})
    return result


def raw_inventory(directory):
    # A participant can choose a filename containing private information. Hash such names for lookup.
    known = {"trace.jsonl", "response.txt", "stderr.txt", "run.json", "grade.json", "change.patch", "files.json",
             "after-files.json", "acceptance.json", "prompt.txt", "common.txt", "appendix.txt", "preflight.json",
             "materials/oracle.json", "materials/outcome.json", "argv.json"}
    return [{"path": key if key in known else None, "relative_path_sha256": hashlib.sha256(key.encode()).hexdigest(),
             "sha256": value} for key, value in sorted(file_map(directory).items())]


def publish(out, dest):
    """Write an allowlisted public derivative and a verifiable index to the retained private series."""
    out, dest = Path(out).resolve(), Path(dest).resolve()
    require(not dest.exists() and not dest.is_relative_to(out), "choose an unused public directory outside the private series")
    aggregate(out)
    private = load(out / "summary.json")
    protocol = protocol_for(out)
    public = {k: private[k] for k in ("protocol_sha256", "conditions", "showcase", "limitations")}
    public["trajectories"] = []
    public["redactions"] = ["Account identifiers, absolute paths, transcripts, free-form diagnostics, code, prompts, patches, "
                            "and grader rationales remain in the private capture. The public index includes SHA-256 for each "
                            "artifact. It hashes participant-controlled path names; verify them against UTF-8 relative paths."]
    raw = {"protocol_sha256": public["protocol_sha256"], "preflight": raw_inventory(out / "preflight"), "runs": {}}
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="receipt-public-", dir=dest.parent) as tmp:
        staging = Path(tmp) / "release"
        runs = staging / "runs"
        runs.mkdir(parents=True)
        save(staging / "protocol.json", {"private_protocol_sha256": public["protocol_sha256"], "orders": protocol["orders"],
                                        "model": "gpt-6.2-sol", "effort": "medium",
                                        "implementation_sha256": protocol["implementation_sha256"],
                                        "source_sha256": protocol["source"]["source_sha256"]})
        for row in private["trajectories"]:
            name = row["id"]
            record = {"id": name, "condition": row["condition"], "phases": {}, "grading": public_grade(row["grading"]),
                      "artifacts": {}, "files_changed": {}}
            raw["runs"][name] = {}
            for phase, info in row["phases"].items():
                record["phases"][phase] = public_phase(info)
                if phase in row["artifacts"]:
                    raw["runs"][name][phase] = raw_inventory(out / name / phase)
                    record["artifacts"][phase] = f"runs/{name}.json"
            if row["grading"] is not None:
                raw["runs"][name]["grading"] = raw_inventory(out / name / "grading")
                record["artifacts"]["grading"] = f"runs/{name}.json"
            for phase, change in row["files_changed"].items():
                record.setdefault("file_counts", {})[phase] = {k: len(v) for k, v in change.items()}
            if "refactor_patch" in row["artifacts"]:
                record["artifacts"]["refactor_patch_index"] = "raw-index.json"
            save(runs / f"{name}.json", record)
            public["trajectories"].append(record)
        save(staging / "raw-index.json", raw)
        save(staging / "summary.json", public)
        (staging / "report.md").write_text(markdown(public) + "\n## Public derivative\n\n" + public["redactions"][0] +
                " [Private artifact index](raw-index.json) · [Public checksums](SHA256SUMS.json)\n", encoding="utf8")
        save(staging / "SHA256SUMS.json", file_map(staging))
        staging.rename(dest)
    return 0
