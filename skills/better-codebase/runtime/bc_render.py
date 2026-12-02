"""Offline report assets and snapshot-bound Markdown output."""
from __future__ import annotations

import base64
import hashlib
import html
import json
from pathlib import Path

ASSETS = Path(__file__).with_name("assets")


def render_html(report):
    script = "\n".join((ASSETS / asset).read_text(encoding="utf-8")
                       for asset in ("report-tabs.js", "report-dropdown.js", "report-export.js",
                                     "evidence-list.js", "report-graph.js", "report.js"))
    css = "\n".join((ASSETS / asset).read_text(encoding="utf-8")
                    for asset in ("report.css", "report-map.css", "report-tabs.css", "evidence-list.css",
                                  "report-dropdown.css", "report-export.css"))
    allowed_script = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    # JSON escapes are decoded by JSON.parse only after the HTML parser finishes.
    payload = json.dumps(report, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    template = (ASSETS / "report.html").read_text(encoding="utf-8")
    return (template.replace("@@SCRIPT_HASH@@", allowed_script).replace("@@CSS@@", css)
            .replace("@@JS@@", script).replace("@@DATA@@", payload))


def render_markdown(report):
    def esc(value):
        text = html.escape(str(value))
        for token in ("\\", "*", "_", "#", "[", "]", chr(96), "|"):
            text = text.replace(token, "\\" + token)
        return text.replace("\n", " ")

    snap = report["snapshot"]
    lines = ["# Better Codebase review", "", f"{report['depth']} · {report['action']} · {esc(', '.join(report['scope']))}",
             "", f"Snapshot {snap['id']} ({snap['overlay']}). Base {snap['base'] or 'empty tree'}.",
             "", "## Coverage", ""]
    for owner, row in report["coverage"].items():
        state = row["status"]
        if state == "reviewed" and not any(f["owner"] == owner and f["status"] in ("open","revised")
                                            for f in report["findings"]):
            state = "Clear"
        lines.append(f"- **{owner}** — {state}. {esc(row['reason'])}")
    lines += ["", "## Findings", ""]
    if not report["findings"]:
        lines.append("No findings recorded." if report["recommendation"] == "Review pending"
                     else "No actionable findings recorded in the inspected scope.")
    for f in report["findings"]:
        lines.extend([f"### {f['id']} · {f['owner']}", "",
                      f"{f['status']} · {f['strength']} · {f['impact']} impact · {f['reach']} reach · "
                      f"{f['confidence']} confidence · {f['change_risk']} change risk", "",
                      esc(f["mechanism"]), "", esc(f["consequence"]), ""])
        for ev in f["evidence"]:
            side = f"Base {ev['revision'][:12]} · " if ev.get("side") == "base" else ""
            lines.append(f"- {side}{esc(ev['path'])}:{ev['line']}–{ev['end_line']}")
        lines += ["", "Smallest change — " + esc(f["smallest_change"]), "",
                  "Verification — " + esc(f["verification"]), "", "Challenge — " + esc(f["challenge"]), ""]
    for key in ("baseline","checks","needs_verification","rejected","sequence","limitations"):
        if report[key]:
            lines += ["", "## " + key.replace("_"," ").capitalize(), ""]
            for value in report[key]:
                if key in ("baseline", "checks"):
                    value = f"{value['status']} · {value['command']} · {value['result']}"
                elif key in ("needs_verification", "rejected"):
                    value = f"{value['item']} — {value['reason']}"
                lines.append("- " + esc(value))
    lines += ["", "## Recommendation", "", report["recommendation"], ""]
    return "\n".join(lines)
