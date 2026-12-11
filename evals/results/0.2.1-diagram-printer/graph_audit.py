"""Audit sealed phase expenses, provisioned graphs and hand-checked participant events."""
import argparse
import json
from pathlib import Path
import sys

SHARED = Path(__file__).resolve().parents[2] / "experiments/supermarket-receipt"
sys.path.insert(0, str(SHARED))
import capture
import reporting


def command_items(trace):
    """Only completed participant shell commands can support a participant observation."""
    items = {}
    for line in trace.read_bytes().splitlines():
        try:
            event = json.loads(line)
        except (UnicodeError, ValueError):
            continue  # Interrupted traces may end with an incomplete event.
        item = event.get("item", {})
        if event.get("type") == "item.completed" and item.get("type") == "command_execution":
            items[item["id"]] = item
    return items


def participant_observation(folder, annotation, trace_hash):
    if annotation is None:
        return None
    if annotation["trace_sha256"] != trace_hash:
        raise ValueError("annotated trace digest changed")
    if trace_hash is None:
        raise ValueError("a skipped phase has no participant trace to annotate")
    items = command_items(folder / "trace.jsonl")

    def item(number, *, output=False):
        if type(number) is not int or number < 0:
            raise ValueError("expected a numeric trace item ID")
        event = items[f"item_{number}"]
        if output and not (event.get("aggregated_output") or "").strip():
            raise ValueError(f"item_{number} has no participant-visible output")
        return number

    queries = []
    for executed, shown, minimum in annotation["queries"]:
        if type(minimum) is not int or minimum < 1:
            raise ValueError("expected a positive number of evidenced query invocations")
        queries.append([item(executed), item(shown, output=True), minimum])
    reads = [item(n, output=True) for n in annotation["reads"]]
    if len(reads) != len(set(reads)) or len(queries) != len({row[0] for row in queries}):
        raise ValueError("count each query batch and graph read once")
    return {"queries": queries, "min_confirmed_queries": sum(row[2] for row in queries),
            "direct_graph_reads": reads, "saw_graph_data": bool(queries or reads)}


def graph_counts(doc):
    calls = [edge for edge in doc["edges"] if edge.get("relation") == "calls"]
    coverage = doc.get("coverage") or {}
    if doc["status"] not in {"ready", "partial", "disabled", "failed", "unavailable"}:
        raise ValueError("unexpected graph status")
    return {
        "status": doc["status"], "nodes": len(doc["nodes"]), "edges": len(doc["edges"]),
        "calls": len(calls), "call_resolution": {
            key: sum(edge.get("resolution") == key for edge in calls) for key in ("resolved", "possible", "unresolved")},
        "extracted": len(coverage.get("extracted_inputs", [])), "inventory_only": len(coverage.get("inventory_only", [])),
        "unparsed": len(coverage.get("unparsed", [])),
    }


def graph_details(folder, record, annotation):
    graph = record.get("graph")
    trace_hash = record["artifacts"].get("trace.jsonl")
    result = {"trace_sha256": trace_hash, "participant": participant_observation(folder, annotation, trace_hash)}
    if (folder / "initial-graph.json").is_file():
        result["initial"] = graph_counts(capture.read(folder / "initial-graph.json"))
    if (folder / "evidence/report.json").is_file():
        result["final"] = graph_counts(capture.read(folder / "evidence/report.json")["graph"])
    if graph is not None:
        result["organizer"] = {key: graph.get(key) for key in (
            "cold_build_seconds", "preparation_seconds", "query_seconds")}
    if (folder / "setup-query.json").is_file():
        query = capture.read(folder / "setup-query.json")
        result["setup_query"] = {"nodes": len(query["nodes"]), "edges": len(query["edges"]),
                                 "truncated": query["truncated"], "traversal_seconds": query.get("seconds")}
    return result


def audit(series, evidence=None):
    if (series / "active.lock").exists():
        raise ValueError("wait for participant capture to finish")
    protocol_hash = capture.sha(series / "protocol.json")
    annotations = {}
    if evidence is not None:
        doc = capture.read(evidence)
        if doc["protocol_sha256"] != protocol_hash:
            raise ValueError("annotations belong to a different protocol")
        annotations = dict(doc["phases"])
    by_arm = {a: [] for a in "ABC"}
    graphs = {}
    for run, arm, phases, _ in reporting.trajectories(series):
        for phase, record in phases.items():
            if record["status"] == "not-run":
                raise ValueError("the series has unsealed phase slots")
            by_arm[arm].append(record)
            folder = series / run / phase
            if arm == "A" or phase == "followup":
                if record.get("graph") or (folder / "initial-graph.json").exists() or (folder / "setup-query.json").exists():
                    raise ValueError("unexpected organizer graph for baseline or neutral session")
                continue
            key = f"{run}/{phase}"
            detail = graph_details(folder, record, annotations.pop(key, None))
            detail["phase_status"] = record["status"]
            graphs[key] = detail
    if annotations:
        raise ValueError("unknown annotated phase")
    return {"protocol_sha256": protocol_hash, "graph_phases": graphs,
            "participant_expenses_by_arm": {arm: reporting.expenses(records) for arm, records in by_arm.items()}}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("series", type=Path)
    cli.add_argument("--evidence", type=Path, help="curated numeric event references bound to private trace hashes")
    args = cli.parse_args()
    print(json.dumps(audit(args.series.resolve(), args.evidence), indent=2))
