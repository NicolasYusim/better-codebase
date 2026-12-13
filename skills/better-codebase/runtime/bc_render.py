"""Offline report assets and snapshot-bound Markdown output."""
from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from pathlib import Path

ASSETS = Path(__file__).with_name("assets")


def impact_notes(report):
    impact = report["impact"]
    if not report["snapshot"]["changed"]:
        return ["No changed paths in the captured scope."]
    notes = [s for s in impact["limitations"] if s not in report["graph"]["limitations"]]
    if coverage := impact.get("path_coverage"):
        notes.insert(0, f"Saved impact includes {coverage['represented']} of {coverage['indexed']} indexed changed paths "
                        f"and {coverage['consumers']} other potential consumer paths.")
    if inventory := impact.get("indexed_candidates"):
        notes.append(f"Before traversal limits · Likely changed declarations {inventory['changed_symbols']} · "
                     f"Direct consumer paths {inventory['direct_consumer_paths']}")
        if "direct_consumers_shown" in impact:
            shown = impact["direct_consumers_shown"]
            notes.append(f"Direct consumer paths shown {shown} · Outside the saved view "
                         f"{inventory['direct_consumer_paths'] - shown}")
    if impact["truncated"] and not impact.get("bounds_hit"):
        notes.insert(0, "Traversal truncated; additional consumers may be outside the result.")
    if impact.get("traversal") == "exhausted_index":
        notes.append("All reachable nodes in the extracted graph were visited. Check dynamic and external consumers separately.")
    elif not notes:
        notes.append("Traversal coverage is unknown. Inspect changed paths and their consumers directly.")
    if not impact["nodes"]:
        notes.append("No structural candidates returned. Affected code may still exist.")
    return list(dict.fromkeys(notes))


def identity():
    """Embed the same local typography, attribution and controls in both surfaces."""
    fonts = []
    for stem, name, weight in [("space", "Space Grotesk", "300 700"), ("plex", "IBM Plex Mono", "500")]:
        folder = ASSETS / "fonts"
        license_text = (folder / f"{stem}-OFL.txt").read_text(encoding="utf-8")
        payload = base64.b64encode((folder / f"{stem}.woff2").read_bytes()).decode()
        fonts.append(f"/* {license_text} */\n@font-face {{font-family:'{name}';font-weight:{weight};"
                     f"font-display:swap;src:url(data:font/woff2;base64,{payload}) format('woff2')}}")
    return {"FONTS": "\n".join(fonts), **{
        file.split(".")[0].upper(): (ASSETS / file).read_text(encoding="utf-8").strip()
        for file in ("brand.html", "theme.html", "identity.css")
    }}


def render_html(report):
    script = "\n".join((ASSETS / asset).read_text(encoding="utf-8")
                       for asset in ("theme.js", "report-tabs.js", "report-dropdown.js", "report-export.js",
                                     "evidence-list.js", "report-graph.js", "report-space.js", "report-image.js",
                                     "report-variants.js", "report.js"))
    css = "\n".join((ASSETS / asset).read_text(encoding="utf-8")
                    for asset in ("report.css", "report-map.css", "report-space.css", "report-tabs.css", "evidence-list.css",
                                  "report-dropdown.css", "report-export.css", "report-variants.css"))
    allowed_script = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    # JSON escapes are decoded by JSON.parse only after the HTML parser finishes.
    payload = json.dumps(report, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    template = (ASSETS / "report.html").read_text(encoding="utf-8")
    notices = "".join("<li>" + html.escape(s) + "</li>" for s in impact_notes(report))
    parts = dict(**identity(), SCRIPT_HASH=allowed_script, CSS=css, JS=script, IMPACT=notices, DATA=payload)
    return re.sub(r"@@([A-Z_]+)@@", lambda token: parts[token[1]], template)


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
    lines += ["", "## Diff impact", "",
              f"{len(snap['changed'])} changed paths · {len(report['impact']['nodes'])} potentially affected nodes.", ""]
    lines.extend("- " + esc(note) for note in impact_notes(report))
    if report.get("diet"):
        diet = report["diet"]
        source = ("Session checked at export" if report["conditions"].get("diet_source") == "session"
                  else "Export only · Session not checked")
        revision = f"Revision {diet['journal_revision']} · " if "journal_revision" in diet else ""
        lines += ["", "## Diff Diet", "", f"{revision}{source}. Recheck the session before applying.",
                  "", f"Selected snapshot at export `{esc(diet['selected_snapshot'])}`."]
        for flag in diet.get("flags", []):
            when = f"after attempt {flag['after_attempt']}" if flag["after_attempt"] else "before the first attempt"
            lines += ["", f"- Reviewer flag {when} · `{esc(flag['snapshot'])}` · Apply blocked for this snapshot. "
                      + esc(flag["reason"])]
        for tree, checks in diet.get("check_conflicts", {}).items():
            lines.append(f"- Conflicting check results for {esc(tree)} · {esc(', '.join(checks))}. "
                         "Capture again with stable inputs.")
        confirmations = {event["candidate"]: event["resolution"] for event in diet.get("resolutions", [])}
        for index, decision in enumerate(diet["decisions"], 1):
            for reason in decision["proposal"].get("limitations", []):
                lines.append(f"- Attempt {index} · Declared gap · {esc(reason)}")
            late = confirmations.get(decision["id"])
            if late:
                lines.append(f"- Attempt {index} · Selected after review at revision {late['journal_revision'] + 1}.")
            if late or (decision["status"] == "accepted" and "resolution" in decision):
                for key, reason in (late or decision["resolution"])["evidence"].items():
                    lines.append(f"- Attempt {index} · Replacement reviewed for gap {esc(key)} · {esc(reason)}")
        if diet.get("approval_sha256"):
            lines += ["", "Inspect **Changes to apply** in the HTML report before approval.",
                      "", f"Application patch SHA-256 `{diet['application_patch_sha256']}`.",
                      "", f"Approval SHA-256 `{diet['approval_sha256']}`."]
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
