"""Bind host observations to bytes, validate the portable report, and recheck evidence."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from bc_core import VERSION, digest, git, identity, relative, safe_path, snapshot, source_id, uncertain_inventory

SCHEMA = json.loads(Path(__file__).with_name("report.schema.json").read_text(encoding="utf-8"))
OWNERS = tuple(SCHEMA["properties"]["coverage"]["properties"])
ROUTING_SAMPLE = 12


def validate(value, rule=SCHEMA, where="report"):
    """Evaluate the JSON Schema keywords used by this bundled schema."""
    if "$ref" in rule:
        return validate(value, SCHEMA["$defs"][rule["$ref"].rsplit("/", 1)[1]], where)
    kinds = {dict: "object", list: "array", str: "string", int: "integer",
             bool: "boolean", type(None): "null"}
    types = rule.get("type", [])
    if isinstance(types, str):
        types = [types]
    if types and kinds.get(type(value)) not in types:
        raise ValueError(f"{where}: expected {' or '.join(types)}")
    if "const" in rule and (type(value) != type(rule["const"]) or value != rule["const"]):
        raise ValueError(f"{where}: unsupported version")
    if "enum" in rule and value not in rule["enum"]:
        raise ValueError(f"{where}: expected one of {rule['enum']}")
    if isinstance(value, dict):
        properties = rule.get("properties", {})
        for key in rule.get("required", []):
            if key not in value:
                raise ValueError(f"{where}: missing {key}")
        for key, item in value.items():
            validate(item, properties.get(key, rule.get("additionalProperties", {})), f"{where}.{key}")
    elif isinstance(value, list):
        if len(value) < rule.get("minItems", 0):
            raise ValueError(f"{where}: expected evidence")
        for i, item in enumerate(value):
            validate(item, rule.get("items", {}), f"{where}[{i}]")
    elif isinstance(value, str):
        if len(value.strip()) < rule.get("minLength", 0) or not re.search(rule.get("pattern", ""), value):
            raise ValueError(f"{where}: invalid text")
    elif type(value) is int and value < rule.get("minimum", value):
        raise ValueError(f"{where}: expected positive line number")


def routes(snap, root, depth, concerns):
    if depth == "full":
        return dict.fromkeys(OWNERS, "Inspect this domain across the declared scope")
    routes = {}
    # Read a bounded slice. Host can refine the routing after tracing the relevant contract.
    samples = snap["selected"][:ROUTING_SAMPLE]
    for path in samples:
        if path in snap["files"]:
            with safe_path(root, path).open("rb") as stream:
                raw = stream.read(4096)
        elif snap["base"] and path in snap["changed"]:
            try:
                _, raw = base_blob(snap, path, max_bytes=4096)
            except ValueError:
                continue  # A deleted gitlink or symlink has no regular source preimage.
        else:
            continue
        if b"\0" in raw:
            continue
        code = raw.decode(errors="replace")
        if re.search(r"\b(export|public|interface|import|require)\b", code):
            routes.setdefault("architecture", f"Inspect boundary and consumers at {path}")
        if re.search(r"\b(assert|expect|raise|throw|retry|transaction|await)\b", code):
            routes.setdefault("testing", f"Trace protected behavior and failure paths at {path}")
        if Path(path).name in {"package.json", "pyproject.toml", "Cargo.toml", "go.mod", "Gemfile"}:
            routes.setdefault("dependencies", f"Check declared package contracts at {path}")
    if not routes and samples:
        routes["maintainability"] = f"Trace the requested behavior starting at {samples[0]}"
    for entry in concerns:
        owner, sep, reason = entry.partition("=")
        if not sep or owner not in OWNERS or not reason.strip():
            raise ValueError("--owner requires domain=contract or risk")
        routes[owner] = reason
    return routes


def base_blob(snap, path, *, max_bytes=None):
    """Read a literal, regular file from the pinned base tree, including deleted paths."""
    revision = snap["base"]
    if (not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", revision)
            or path not in snap["changed"] or relative(path) != path):
        raise ValueError(f"base evidence requires a changed path and a base commit: {path!r}")
    entry = git(snap["root"], "--literal-pathspecs", "ls-tree", "--full-tree", "-z", revision, "--", path)
    if not entry:
        raise ValueError(f"no base file for {path!r}")
    header, name = entry.removesuffix(b"\0").split(b"\t", 1)
    mode, kind, oid = header.split()
    if name != os.fsencode(path) or kind != b"blob" or mode not in (b"100644", b"100755"):
        raise ValueError(f"base evidence requires a regular file: {path!r}")
    blob = oid.decode("ascii")
    if max_bytes is not None and int(git(snap["root"], "cat-file", "-s", blob)) > max_bytes:
        return blob, b""  # Keep quick reconnaissance bounded even for a deleted binary.
    return blob, git(snap["root"], "cat-file", "blob", blob)


def evidence(root, snap, location):
    if not isinstance(location, dict):
        raise ValueError("evidence must be an object with path and line")
    path = location.get("path")
    if not isinstance(path, str):
        raise ValueError("evidence path must be text")
    start = location.get("line")
    end = location.get("end_line", start)
    if type(start) is not int or type(end) is not int or not 1 <= start <= end <= start + 99:
        raise ValueError("expected an evidence span of 1 to 100 lines")
    side = location.get("side", "current")
    anchor = {}
    if side == "base":
        blob, data = base_blob(snap, path)
        anchor = dict(side="base", revision=snap["base"], blob=blob)
    elif side == "current":
        if path not in snap["files"]:
            raise ValueError(f"evidence outside snapshot: {path!r}")
        data = safe_path(root, path).read_bytes()
        if digest(data) != snap["files"][path]:
            raise ValueError(f"evidence changed while reading {path}")
    else:
        raise ValueError("expected evidence side base or current")
    lines = data.decode("utf-8", errors="replace").splitlines()
    if end > len(lines):
        raise ValueError(f"evidence out of range: {path}:{end}")
    return dict(path=path, line=start, end_line=end, fingerprint=digest(data),
                snippet="\n".join(lines[start - 1:end]), **anchor)


def finding_id(owner, key):
    # The host supplies a persistent semantic key (contract + mechanism).
    return "BC-" + identity([owner, key])[:16]


def make_report(snap, root, args, observations, graph, impact, diet):
    selected = routes(snap, root, args.depth, args.owner)
    coverage = {owner: dict(status="not_reviewed", reason=selected.get(owner, "Outside initial reconnaissance"))
                for owner in OWNERS}
    limitations = list(graph["limitations"])
    # Standalone queries carry extractor caveats. The report already stores them under graph.
    impact = dict(impact, limitations=[s for s in impact["limitations"] if s not in limitations])
    if snap["omitted"]:
        limitations.append(f"{len(snap['omitted'])} filesystem entries omitted; inspect snapshot.omitted")
    report = dict(schema_version=1, tool_version=VERSION, snapshot=snap, scope=snap["scope"],
                  depth=args.depth, action=args.action, coverage=coverage, routing=selected,
                  conditions=dict(created=datetime.now(timezone.utc).isoformat(), tools=args.tool,
                                  checks=args.check, graph_mode=args.graph or "auto"),
                  graph=graph, impact=impact, diet=diet, findings=[], checks=[], baseline=[],
                  needs_verification=[], rejected=[], limitations=limitations, sequence=[],
                  recommendation="Review pending")
    if diet is not None:
        report["conditions"]["diet_source"] = "session" if args.diet_session else "export"
    if observations is not None:
        if not isinstance(observations, dict) or observations.get("snapshot") != snap["id"]:
            raise ValueError("observations require the current snapshot id; review changed evidence")
        if graph.get("python_roots") and "graph_id" not in observations:
            raise ValueError("supply the current graph id or explicit null for source-only observations")
        if observations.get("graph_id") is not None:
            if not graph.get("graph_id") or observations["graph_id"] != graph["graph_id"]:
                raise ValueError("observations require the current graph id; reinspect dependencies")
            if graph.get("cacheable") is False:
                raise ValueError("cannot bind observations to a failed graph extraction")
            report["conditions"]["evidence_graph_id"] = graph["graph_id"]
        for key in observations:
            if key not in {"snapshot","graph_id","coverage","findings","baseline","checks","needs_verification",
                           "rejected","limitations","sequence","recommendation"}:
                raise ValueError(f"unknown observation field {key}")
        overrides = observations.get("coverage", {})
        if not isinstance(overrides, dict) or set(overrides) - set(OWNERS):
            raise ValueError("coverage must map owner names to inspection results")
        coverage.update(overrides)
        for key in ("baseline","checks","needs_verification","rejected","sequence","recommendation"):
            if key in observations:
                report[key] = observations[key]
        extra = observations.get("limitations", [])
        validate(extra, SCHEMA["properties"]["limitations"], "limitations")
        limitations.extend(extra)
        items = observations.get("findings", [])
        if not isinstance(items, list):
            raise ValueError("findings must be an array")
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("evidence"), list):
                raise ValueError("finding requires a list of evidence locations")
            bound = dict(item, snapshot=snap["id"], status=item.get("status", "open"),
                         id=finding_id(item.get("owner"), item.get("key")),
                         evidence=[evidence(root, snap, loc) for loc in item["evidence"]])
            report["findings"].append(bound)
    validate_report(report)
    return report


def validate_report(report):
    from bc_graph import validate_graph
    validate(report)
    validate_graph(report["graph"])
    snap = report["snapshot"]
    if (source_id(snap) != snap["id"] and
            identity({k:v for k,v in snap.items() if k != "id"}) != snap["id"]):
        raise ValueError("snapshot content does not match its id")
    if report["graph"]["snapshot"] != snap["id"] or report["scope"] != snap["scope"]:
        raise ValueError("report components refer to different snapshots or scopes")
    bound = report["conditions"].get("evidence_graph_id")
    if bound is not None and bound != report["graph"].get("graph_id"):
        raise ValueError("observations refer to another graph")
    for edge in report["graph"]["edges"]:
        anchor = edge["evidence"]
        if snap["files"].get(anchor["path"]) != anchor["fingerprint"]:
            raise ValueError("graph evidence differs from the reviewed bytes")
    diet = report["diet"]
    if diet is not None:
        from bc_diet_journal import validate_journal
        validate_journal(diet)
        if diet["schema_version"] >= 2 and "journal_revision" not in diet:
            raise ValueError("flagged Diff Diet report is missing its journal revision")
    seen = set()
    selected = set(snap["selected"])
    for record in report["checks"] + report["baseline"]:
        if record["snapshot"] != snap["id"]:
            raise ValueError("check belongs to another snapshot")
    for finding in report["findings"]:
        fid = finding["id"]
        if (fid in seen or finding_id(finding["owner"], finding["key"]) != fid
                or finding["snapshot"] != snap["id"]):
            raise ValueError("inconsistent or duplicate finding identity")
        seen.add(fid)
        if report["coverage"][finding["owner"]]["status"] != "reviewed":
            raise ValueError(f"{fid}: owner must record the inspection")
        if not any(ev["path"] in selected or (ev.get("side") == "base" and ev["path"] in snap["changed"])
                   for ev in finding["evidence"]):
            raise ValueError(f"{fid}: cite a defining or affected location inside the reviewed scope")
        for ev in finding["evidence"]:
            if ev.get("side") == "base":
                # Offline validation binds the citation to the declared comparison.
                # Recheck verifies its object ID, bytes and snippet against Git.
                anchored = (ev.get("revision") == snap["base"] and ev["path"] in snap["changed"]
                            and relative(ev["path"]) == ev["path"]
                            and len(ev.get("blob", "")) in (40, 64)
                            and len(ev["blob"]) == len(snap["base"]))
            else:
                anchored = ev["fingerprint"] == snap["files"].get(ev["path"])
            if not anchored or not ev["line"] <= ev["end_line"] < ev["line"] + 100:
                raise ValueError(f"{fid}: evidence does not belong to the snapshot")
        if finding["strength"] == "INFERRED" and finding["confidence"] == "HIGH":
            raise ValueError("inferred risks require lower confidence and verification")
        if report["depth"] == "quick" and (finding["strength"] == "INFERRED" or finding["impact"] == "LOW"):
            raise ValueError("quick review accepts medium/high supported or proven findings")
    if len(seen) > (7 if report["depth"] == "quick" else 20):
        raise ValueError("finding cap exceeded; consolidate or prioritize findings")
    if report["recommendation"] == "No change" and (
        any(f["status"] in ("open","revised") for f in report["findings"])
        or not any(c["status"] == "reviewed" for c in report["coverage"].values())
    ):
        raise ValueError("No change requires inspection and zero actionable findings")
    if (report["recommendation"] == "Implement now"
            and not any(f["status"] in ("open", "revised") and f["confidence"] == "HIGH"
                        and f["strength"] in ("SUPPORTED", "PROVEN") for f in report["findings"])):
        raise ValueError("Implement now requires an open high-confidence finding")
    if (report["recommendation"] == "Implement now" and report["needs_verification"]
            and report["checks"] and not any(c["status"] == "passed" for c in report["checks"])):
        raise ValueError("Implement now needs a verified path; plan the remaining checks first")


def recheck(report, repo, python_roots=None):
    validate_report(report)
    old = report["snapshot"]
    current = snapshot(repo, old["scope"], old["base"] or None, exclude=old["exclude"], diff=old["diff"])
    if current["root"] != old["root"]:
        raise ValueError("report belongs to a different worktree; start a new review")
    decisions = []
    for item in report["findings"]:
        changed = []
        for ev in item["evidence"]:
            path = ev["path"]
            if ev.get("side") == "base":
                stored = evidence(Path(old["root"]), old, ev)
                mismatch = any(stored[k] != ev[k] for k in ("blob", "fingerprint", "snippet"))
                overlay_changed = (path not in current["changed"] or any(
                    old.get(field, {}).get(path) != current.get(field, {}).get(path)
                    for field in ("files", "modes", "omitted")))
                if mismatch or overlay_changed:
                    changed.append(path)
            elif (current["files"].get(path) != ev["fingerprint"] or
                  evidence(Path(current["root"]), current, ev)["snippet"] != ev["snippet"]):
                changed.append(path)
        state = "reinspect_changed_evidence" if changed else "confirm_mechanism"
        if item["status"] in {"resolved","withdrawn"}:
            state = "closed"
        decisions.append(dict(id=item["id"], state=state, changed=changed, verification=item["verification"]))
    runtime_changed = old["runtime_version"] != current["runtime_version"]
    comparable = dict(current, runtime_version=old["runtime_version"], id=old["id"])
    incomplete = uncertain_inventory(old) or uncertain_inventory(current)
    source = "unknown" if incomplete else "unchanged" if comparable == old else "changed"
    freshness = ("incomplete_snapshot" if incomplete else "changed_snapshot" if source == "changed"
                 else "runtime_changed" if runtime_changed else "same_snapshot")
    graph = report["graph"]
    graph_state = "not_run"
    bound = "evidence_graph_id" in report["conditions"]
    if graph.get("graph_id"):
        if source != "unchanged":
            graph_state = source
        elif bound or python_roots is not None:
            from bc_graph import build
            roots = graph.get("python_roots", ()) if python_roots is None else python_roots
            rebuilt = build(repo, current, mode="build", write_cache=False, python_roots=roots)
            graph_state = ("unknown" if not rebuilt.get("graph_id") or not rebuilt.get("cacheable") or rebuilt["status"] == "unavailable"
                           else "unchanged" if rebuilt["graph_id"] == graph["graph_id"] else "changed")
    stale = bound and graph_state != "unchanged"
    if stale and freshness == "same_snapshot":
        freshness = "graph_changed" if graph_state == "changed" else "graph_unknown"
    return dict(graph_freshness=graph_state, previous=old["id"], current=current["id"], freshness=freshness, findings=decisions,
                runtime_changed=runtime_changed, source_freshness=source, requires_reinspection=source != "unchanged" or stale,
                limitations=["Some omitted entries cannot be compared. Inspect them directly."] if incomplete else [],
        instructions="Read current evidence and consumers. Reproduce the mechanism before editing. "
                     "Close resolved findings or revise evidence and verification under the current snapshot.")
