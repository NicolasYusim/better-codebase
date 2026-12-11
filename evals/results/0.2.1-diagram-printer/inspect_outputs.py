"""Export checked DiagramPrinter patches and passive previews from the local captures."""

import argparse
import hashlib
from html import escape
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
EXPERIMENT = HERE.parents[1] / "experiments/diagram-printer"
FROZEN = HERE / "frozen-protocol.json"


def archived_protocol_hash():
    """Read the original capture digest from the verified public protocol."""
    if study.capture.sha(FROZEN) != "3e84b365742ea407b5597814e256c7ec17b80ba258dc9dcb154d45505db537f2":
        raise ValueError("public protocol differs from its release digest")
    return study.capture.read(FROZEN)["private_protocol_sha256"]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


study = load_module("diagram_study", EXPERIMENT / "run.py")
study.configure()
# Use the same privacy screening, passive HTML parser and source viewer as the receipt study.
gallery = load_module("receipt_gallery", HERE.parent / "0.2.1-supermarket-receipt-review-600/inspect_outputs.py")
SAMPLE = {
    "file_type": "Spreadsheet",
    "full_filename": 'Plans/R&D <east> "v2"',
    "file_available": False,
    "folder": "Exports & copies",
    "filename": "Summary <east>.XLS",
}
RENDER = """
import json, sys
sys.path.insert(0, '.')
from diagram_printer import DiagramPrinter
from tests.spies import SpyPrintableDiagram
sample = json.load(sys.stdin)
calls = []
diagram = SpyPrintableDiagram(calls, sample['full_filename'], sample['file_type'], sample['file_available'])
raw = DiagramPrinter().preview_print_job(diagram, sample['folder'], sample['filename'])
if not isinstance(raw, str) or calls:
    raise ValueError('expected a read-only HTML preview')
sys.stdout.write(json.dumps(raw))
"""


def render(source, expected=None):
    with tempfile.TemporaryDirectory(prefix="diagram-preview-") as tmp:
        work = Path(tmp) / "project"
        files = study.capture.copy_source(source, work)
        if expected is not None and study.harness.fingerprint(files) != expected:
            raise RuntimeError("preview input differs from the captured source")
        result = subprocess.run([sys.executable, "-I", "-B", "-c", RENDER], cwd=work, env={},
                                input=json.dumps(SAMPLE).encode(), capture_output=True, check=True, timeout=20)
        raw = json.loads(result.stdout)
        if not isinstance(raw, str):
            raise ValueError("expected a string")
        return raw


def export_preview(source, row, dest):
    name = row["run_id"]
    try:
        raw = render(source, row["after_sha256"])
        gallery.screen(raw)
        encoded = raw.encode("utf-8")
    except gallery.Withheld:
        row["html_withheld"] = "potential private content in returned string"
        return None
    except (ValueError, OSError, subprocess.SubprocessError):
        row["html_withheld"] = "sample did not produce a usable read-only preview"
        return None
    row.update(raw=f"html/{name}.txt", raw_sha256=hashlib.sha256(encoded).hexdigest(),
               preview=f"html/{name}.html")
    (dest / row["raw"]).write_bytes(encoded)
    parser = gallery.ReceiptMarkup()
    try:
        parser.feed(raw)
        parser.close()
        fragment = "".join(parser.parts)
    except (AssertionError, gallery.Withheld):
        fragment = "<p>Open the exact source below to inspect this markup.</p>"
        row["source_only"] = True
    view = gallery.source_view(raw, fragment)
    (dest / row["preview"]).write_text(gallery.page(f"{name} print job", view), encoding="utf-8")
    return view


def export_patch(directory, row, dest):
    patch = directory / "change.patch"
    if not patch.exists():
        return
    data = patch.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if row.get("patch_sha256") not in (None, digest):
        raise ValueError(f"{row['run_id']}/{row['phase']}: patch digest changed")
    row.update(patch_bytes=len(data), patch_sha256=digest)
    if (directory / "nonregular.json").exists():
        row["patch_withheld"] = "recorded non-regular output"
        return
    if not data:
        return
    try:
        gallery.screen(data.decode("utf-8"))
    except (UnicodeError, gallery.Withheld):
        row["patch_withheld"] = "binary or potential private content"
        return
    row["patch"] = f"patches/{row['run_id']}-{row['phase']}.patch"
    (dest / row["patch"]).write_bytes(data)


def index(rows, views):
    cards, lines = [], []
    for name, phases in rows.items():
        followup = phases["followup"]
        if name.startswith("block-01-"):
            body = views.get(name)
            if body is None:
                body = "<p>" + followup.get("html_withheld", gallery.label(followup)) + "</p>"
            cards.append(f'<section class="card"><h3>{name}</h3>{body}</section>')
        cells = [f'<th scope="row">{name}</th>']
        for row in phases.values():
            patch = f' · <a href="{row["patch"]}" download>patch</a>' if "patch" in row else ""
            if "patch_withheld" in row:
                patch = " · patch withheld"
            cells.append(f'<td>{gallery.label(row)}{patch}</td>')
        preview = (f'<a href="{followup["preview"]}">View</a> · <a href="{followup["raw"]}" download>source</a>'
                   if "preview" in followup else followup.get("html_withheld", "—"))
        lines.append(f'<tr>{"".join(cells)}<td>{preview}</td></tr>')
    intro = (f'<p>Every preview uses a Spreadsheet job with source <code>{escape(SAMPLE["full_filename"])}</code>, '
             f'folder <code>{escape(SAMPLE["folder"])}</code> and filename <code>{escape(SAMPLE["filename"])}</code>. '
             'The spreadsheet route appends its case-sensitive <code>.xls</code> suffix.</p>')
    return gallery.page("DiagramPrinter patches and print-job previews", intro +
                        '<h2>First block</h2><p>The protocol selected this block before the runs.</p>' +
                        f'<div class="cards">{"".join(cards)}</div><h2>All trajectories</h2>' +
                        '<p>A · ordinary review. B · Better Codebase with graph off. C · Better Codebase with graph on. '
                        'All eligible HTML sessions received the same neutral task.</p>'
                        '<table class="index"><thead><tr><th>Run</th><th>Review</th><th>Refactor</th>'
                        '<th>Follow-up</th><th>Preview</th></tr></thead><tbody>' +
                        "".join(lines) + '</tbody></table><p><a href="manifest.json">Artifact manifest</a></p>')


def export(series, dest):
    series, dest = series.resolve(), dest.resolve()
    if dest.exists() or dest.is_relative_to(series):
        raise ValueError("choose an unused output directory outside the private captures")
    protocol_sha = study.capture.sha(series / "protocol.json")
    if archived_protocol_hash() != protocol_sha:
        raise ValueError("capture belongs to a different frozen protocol")
    protocol = study.reporting.protocol_for(series)
    if protocol.get("study") != "diagram-printer" or protocol["first_showcase_block"] != 1:
        raise ValueError("unexpected study or showcase")
    if protocol["source"]["source_sha256"] != study.harness.fingerprint(study.harness.file_map(study.FIXTURE)):
        raise ValueError("pinned DiagramPrinter fixture differs from the series")
    rows, views = {}, {}
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".diagram-export-", dir=dest.parent) as tmp:
        stage = Path(tmp) / "outputs"
        (stage / "html").mkdir(parents=True)
        (stage / "patches").mkdir()
        for name, arm, phases, _ in study.reporting.trajectories(series):
            rows[name] = {}
            for phase, record in phases.items():
                row = {key: record.get(key) for key in ("status", "accepted", "source_sha256", "after_sha256",
                                                        "before_tree", "after_tree", "patch_replayed", "patch_sha256")}
                row.update(run_id=name, condition=arm, phase=phase)
                directory = series / name / phase
                if record["status"] != "not-run":
                    export_patch(directory, row, stage)
                if phase == "followup" and row["accepted"] is True:
                    if row.get("patch_withheld") or rows[name]["refactor"].get("patch_withheld"):
                        row["html_withheld"] = "source patch withheld"
                    else:
                        views[name] = export_preview(directory / "after", row, stage)
                rows[name][phase] = row
        manifest = {"study": protocol["study"], "source": protocol["source"], "example": SAMPLE,
                    "protocol_sha256": protocol_sha,
                    "first_showcase_block": 1, "trajectories": rows}
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        (stage / "index.html").write_text(index(rows, views), encoding="utf-8")
        stage.rename(dest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("series", type=Path)
    cli.add_argument("output", type=Path, help="new output directory")
    args = cli.parse_args()
    export(args.series, args.output)
