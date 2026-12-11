"""Read only sealed implementation slots and summarize delivery of the common review and skill text."""
import argparse
from difflib import SequenceMatcher
import json
from pathlib import Path
import sys


def visible_reference(trace, old, new_paragraph):
    # Two independent, substantive lines distinguish the reference from a
    # command or path printed by another file. The new text is independently identifiable.
    old_lines = {line.strip() for line in old.splitlines() if len(line.strip()) >= 55}
    sentences = [sentence.strip() for sentence in new_paragraph.removesuffix(".").split(". ")]
    body, whole, part = [], [], []
    mentions = []
    for line in trace.read_bytes().splitlines():
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        item = event.get("item", {})
        if (event.get("type") != "item.completed" or item.get("type") != "command_execution"
                or item.get("exit_code") != 0):
            continue
        command = item.get("command", "")
        text = " ".join(item.get("aggregated_output", "").split())
        number = item["id"]
        if "safe-implementation" in command:
            mentions.append(number)
        if any(sentence in text for sentence in sentences):
            part.append(number)
        if new_paragraph in text:
            whole.append(number)
        if len([s for s in old_lines if s in text]) >= 2 or number in part:
            body.append(number)
    return dict(named_command_events=mentions, visible_reference_events=body,
                visible_new_sentence_events=part, visible_full_new_paragraph_events=whole)


def audit(series, implement):
    protocol = implement.study.settings(series)
    changed = implement.study.CHANGED
    old = implement.study.skill_files("B")[changed].decode()
    new = implement.study.skill_files("C")[changed].decode()
    before, after = old.splitlines(), new.splitlines()
    edits = [(kind, [s for s in after[j:k] if s.strip()])
             for kind, _, _, j, k in SequenceMatcher(None, before, after).get_opcodes() if kind != "equal"]
    if len(edits) != 1 or edits[0][0] != "insert" or len(edits[0][1]) != 1:
        raise ValueError("expected one inserted paragraph in the implementation reference")
    paragraph = edits[0][1][0].strip()
    rows = []
    for case in implement.study.FIXTURES:
        for block, order in enumerate(protocol["orders"][case], 1):
            for arm in order:
                directory = series / case / f"block-{block:02d}-{arm}"
                rec = implement.verify_run(directory, protocol)
                trace = directory / "trace.jsonl"
                exposure = visible_reference(trace, old, paragraph)
                graph_record = {}
                for name in ("initial-report.json", "report.json"):
                    path = directory / name
                    if path.exists():
                        graph = implement.capture.read(path)["graph"]
                        graph_record[name] = {"status": graph["status"], "nodes": len(graph["nodes"]),
                                              "edges": len(graph["edges"])}
                rows.append(dict(case=case, block=block, arm=arm, status=rec["status"], accepted=rec["accepted"],
                                 review_sha256=rec["review_sha256"], task_sha256=rec["task_sha256"],
                                 skills_sha256=rec["skills_sha256"], model=rec.get("model_observed"),
                                 effort=rec.get("effective_effort"), graph_reports=graph_record,
                                 response_sha256=implement.capture.sha(directory / "response.txt"),
                                 trace_sha256=implement.capture.sha(trace), **exposure))
    counts = {}
    for arm in "ABC":
        subset = [r for r in rows if r["arm"] == arm]
        counts[arm] = dict(slots=len(subset), captured=sum(r["status"] == "captured" for r in subset),
                           accepted=sum(r["accepted"] is True for r in subset),
                           reference_visible=sum(bool(r["visible_reference_events"]) for r in subset),
                           new_sentence_visible=sum(bool(r["visible_new_sentence_events"]) for r in subset),
                           whole_new_paragraph_visible=sum(bool(r["visible_full_new_paragraph_events"]) for r in subset))
    return dict(protocol_sha256=implement.capture.sha(series / "protocol.json"), counts=counts,
                reviews=protocol["reviews"], skill_fingerprints=protocol["skills"],
                method=("Source and prompts are verified against the frozen protocol. Visible content comes from "
                        "successful completed shell-command output. References require two intact substantive lines "
                        "from the old document in one output or an identifiable whole sentence from the inserted text. "
                        "The exact full paragraph is measured separately. A visible paragraph establishes exposure; "
                        "the comparison of code quality uses the sealed blind ballots."), runs=rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("series", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments/refactor-diff-check"))
    import implement
    data = audit(args.series.resolve(), implement)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(json.dumps(data["counts"], ensure_ascii=False))
