#!/usr/bin/env python3
"""Export participant patches and post-study HTML examples from a completed, verified series."""
import argparse
import hashlib
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'experiments/supermarket-receipt'))
import capture
from host import harness

PHASES = ('review', 'refactor', 'followup')
SAMPLE = {
    'items': [['Tomato & basil', 'EACH', 2, 1.25, 2.50], ['Pears', 'KILO', 0.75, 2.40, 1.80]],
    'discount': [0, 'Mix & match', -0.30],
    'expected_total': '4.00',
}
RENDER = '''
import json, sys
sys.path.insert(0, '.')
from model_objects import Discount, Product, ProductUnit
from receipt import Receipt
from html_receipt_printer import HtmlReceiptPrinter
s = json.load(sys.stdin)
receipt = Receipt()
products = []
for name, unit, quantity, price, line_total in s['items']:
    product = Product(name, ProductUnit[unit])
    products.append(product)
    receipt.add_product(product, quantity, price, line_total)
index, label, amount = s['discount']
receipt.add_discount(Discount(products[index], label, amount))
value = HtmlReceiptPrinter().print_receipt(receipt)
if not isinstance(value, str):
    raise TypeError('expected a string')
sys.stdout.write(json.dumps(value))
'''


class Withheld(ValueError):
    """An export decision safe to publish without the participant's text."""


def screen(text):
    private = (r'(?i)(?:/(?:Users|home|private|var/folders|tmp)/|[A-Z]:[\\/]Users[\\/]|'
               r'\b[\w.+-]+@[\w.-]+\.[A-Z]{2,}|\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b|'
               r'-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-|gh[pousr]_|github_pat_|AKIA|xox[bp]-)[\w-]{10,}|'
               r'\bBearer\s+[\w.+/=-]{10,}|\bGIT binary patch\b)')
    if re.search(private, text) or any(not c.isprintable() and c not in '\n\r\t\u00a0' for c in text):
        raise Withheld('private identifier, opaque binary data or control character')


class ReceiptMarkup(HTMLParser):
    """Reconstruct a passive fragment from escaped text and supported receipt markup."""
    tags = set('table caption colgroup col thead tbody tfoot tr th td section article header footer main div span p pre code b i strong em small ul ol li dl dt dd h1 h2 h3 h4 h5 h6 br hr'.split())
    void = {'br', 'hr', 'col'}
    wrappers = {'html', 'head', 'body', 'title'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag == 'meta' and len(attrs) == 1 and attrs[0][0] == 'charset' and (attrs[0][1] or '').lower() == 'utf-8':
            return
        if tag not in self.tags | self.wrappers:
            raise Withheld('unsupported markup in returned HTML')
        kept = []
        for key, value in attrs:
            if key not in {'class', 'id', 'colspan', 'rowspan', 'scope', 'headers', 'role', 'aria-label', 'lang'} or value is None:
                raise Withheld('unsupported attribute in returned HTML')
            if key in {'colspan', 'rowspan', 'scope'}:
                kept.append(f' {key}="{escape(value, quote=True)}"')
        if tag not in self.wrappers and 'head' not in self.stack:
            self.parts.append(f'<{tag}{"".join(kept)}>')
        if tag not in self.void:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.void and tag != 'meta':
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            raise Withheld('unbalanced markup in returned HTML')
        if tag not in self.wrappers and 'head' not in self.stack:
            self.parts.append(f'</{tag}>')

    def handle_data(self, data):
        if 'head' not in self.stack and 'title' not in self.stack:
            self.parts.append(escape(data))

    def close(self):
        super().close()
        if self.stack:
            raise Withheld('unbalanced markup in returned HTML')


def render(after, expected):
    with tempfile.TemporaryDirectory(prefix='receipt-preview-') as tmp:
        work = Path(tmp) / 'project'
        if harness.fingerprint(capture.copy_source(after, work)) != expected:
            raise ValueError('preview copy inventory mismatch')
        cmd = [sys.executable, '-I', '-B', '-c', RENDER]
        try:
            result = subprocess.run(cmd, cwd=work, env={}, input=json.dumps(SAMPLE).encode(),
                                    capture_output=True, check=True, timeout=20)
            raw = json.loads(result.stdout)
            if not isinstance(raw, str):
                raise TypeError('expected string')
        except (subprocess.SubprocessError, TypeError, ValueError) as exc:
            raise Withheld('printer did not produce a single string within the preview limit') from exc
    screen(raw)
    parsed = ReceiptMarkup()
    try:
        parsed.feed(raw)
        parsed.close()
    except AssertionError as exc:
        raise Withheld('unrecognized declaration in returned HTML') from exc
    return raw, ''.join(parsed.parts)


STYLE = '''body{max-width:76rem;margin:2rem auto;padding:0 1rem;font:1rem/1.5 system-ui;color:#202020}
a{color:#154f83} .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,20rem),1fr));gap:1rem}
.card{border:1px solid #aaa;padding:1rem;min-width:0} .card h3{margin-top:0} pre{white-space:pre-wrap;overflow-wrap:anywhere}
.index{border-collapse:collapse;width:100%} .index th,.index td{padding:.4rem;text-align:left;border-bottom:1px solid #ccc}'''


def page(title, body):
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            f'<title>{title}</title><style>{STYLE}</style><main><h1>{title}</h1>{body}</main></html>\n')


def source_view(raw, fragment):
    return f'{fragment}<details><summary>Exact HTML source</summary><pre><code>{escape(raw)}</code></pre></details>'


def inspect_phase(directory, protocol_sha, expected_input):
    record = capture.read(directory / 'run.json')
    actual = harness.file_map(directory)
    actual.pop('run.json')
    run_id, phase = directory.parent.name, directory.name
    if (actual != record['artifacts'] or record['run_id'] != run_id or record['phase'] != phase or
            record['condition'] != run_id[-1] or record['protocol_sha256'] != protocol_sha):
        raise ValueError(f'{run_id}/{phase}: phase identity or captured files disagree')
    row = {key: record.get(key) for key in ('run_id', 'phase', 'status', 'accepted', 'source_sha256', 'after_sha256',
                                             'before_tree', 'after_tree', 'patch_replayed')}
    if row['status'] == 'skipped':
        if actual or row['accepted'] is not None:
            raise ValueError(f'{run_id}/{phase}: invalid skipped phase')
        return row
    if row['status'] not in {'captured', 'failed'} or (row['accepted'] is not None and type(row['accepted']) is not bool):
        raise ValueError(f'{run_id}/{phase}: invalid outcome')
    for tree, inventory, key in [('source', 'files.json', 'source_sha256'), ('after', 'after-files.json', 'after_sha256')]:
        files = harness.file_map(directory / tree)
        if files != capture.read(directory / inventory) or harness.fingerprint(files) != row[key]:
            raise ValueError(f'{run_id}/{phase}: {tree} inventory mismatch')
    if (row['source_sha256'] != expected_input[0] or
            row['patch_replayed'] and (row['before_tree'] != expected_input[1] or not re.fullmatch('[0-9a-f]{40}', row['after_tree']))):
        raise ValueError(f'{run_id}/{phase}: phase source or tree identity mismatch')
    if row['accepted'] is True and (row['status'] != 'captured' or row['patch_replayed'] is not True):
        raise ValueError(f'{run_id}/{phase}: unexpected accepted phase')
    if phase == 'review' and row['accepted'] is True and row['before_tree'] != row['after_tree']:
        raise ValueError(f'{run_id}/{phase}: accepted review changed the source')
    if row['status'] == 'captured' and phase != 'review' and capture.read(directory / 'acceptance.json')['passed'] is not row['accepted']:
        raise ValueError(f'{run_id}/{phase}: acceptance record disagrees')
    digest = actual.get('change.patch')
    if record.get('patch_sha256') is not None and record['patch_sha256'] != digest:
        raise ValueError(f'{run_id}/{phase}: patch digest mismatch')
    row['patch_sha256'] = digest
    return row


def export_phase(directory, row, dest, withheld_input):
    run_id, phase = row['run_id'], row['phase']
    if row.get('patch_sha256'):
        patch = (directory / 'change.patch').read_bytes()
        if hashlib.sha256(patch).hexdigest() != row['patch_sha256']:
            raise ValueError(f'{run_id}/{phase}: patch changed during export')
        row['patch_bytes'] = len(patch)
        if patch:
            try:
                screen(patch.decode('utf-8'))
            except (UnicodeError, Withheld):
                row['patch_withheld'] = 'binary or potential private content'
            else:
                row['patch'] = f'patches/{run_id}-{phase}.patch'
                (dest / row['patch']).write_bytes(patch)
    if phase == 'followup' and row['accepted'] is True:
        if withheld_input or 'patch_withheld' in row:
            row['html_withheld'] = 'source patch withheld at privacy screening'
            return None
        try:
            raw, fragment = render(directory / 'after', row['after_sha256'])
        except Withheld as exc:
            row['html_withheld'] = str(exc)
        else:
            row.update(raw=f'html/{run_id}.txt', preview=f'html/{run_id}.html')
            (dest / row['raw']).write_bytes(raw.encode('utf-8'))
            row['raw_sha256'] = capture.sha(dest / row['raw'])
            view = source_view(raw, fragment)
            (dest / row['preview']).write_text(page(f'{run_id} receipt', view), encoding='utf-8')
            return view
    return None


def label(row):
    return 'accepted' if row['accepted'] is True else 'rejected' if row['status'] == 'captured' else row['status']


def index(rows, showcase, views):
    cards, lines = [], []
    for run_id, phases in rows.items():
        followup = phases['followup']
        if run_id.startswith(f'block-{showcase:02d}-'):
            contents = views.get(run_id) or '<p>' + followup.get('html_withheld', f'HTML follow-up {label(followup)}') + '.</p>'
            cards.append(f'<section class="card"><h3>{run_id}</h3>{contents}</section>')
        fields = [f'<th scope="row">{run_id}</th>']
        for row in phases.values():
            patch = f' · <a href="{row["patch"]}" download>patch</a>' if 'patch' in row else ''
            fields.append(f'<td>{label(row)}{patch}' + (' · patch withheld' if 'patch_withheld' in row else '') + '</td>')
        preview = (f'<a href="{followup["preview"]}">View</a> · <a href="{followup["raw"]}" download>source</a>'
                   if 'preview' in followup else followup.get('html_withheld', '—'))
        lines.append(f'<tr>{"".join(fields)}<td>{preview}</td></tr>')
    return page('Participant patches and HTML receipts',
                '<p>This post-study example uses the same receipt for every accepted printer. Two units of Tomato &amp; basil '
                'at 1.25 cost 2.50. Pears at 2.40 per kilo cost 1.80 for 0.750 kg. The Mix &amp; match discount of '
                '−0.30 brings the total to 4.00.</p>'
                f'<h2>Block {showcase}</h2><p>The frozen protocol selected this block. Each card shows its assigned run, '
                'including missing submissions. Receipt markup uses browser defaults. Expand the source to see the returned string.</p>'
                f'<div class="cards">{"".join(cards)}</div><h2>All trajectories</h2><p>A · ordinary review. B · Better Codebase, '
                'graph disabled. C · Better Codebase, graph enabled. Phase outcomes come from the recorded experiment.</p>'
                '<table class="index"><thead><tr><th>Run</th><th>Review</th><th>Refactor</th><th>Follow-up</th><th>HTML</th>'
                f'</tr></thead><tbody>{"".join(lines)}</tbody></table><p><a href="manifest.json">Digests and file index</a></p>')


def export(series, dest):
    series, dest = series.resolve(), dest.resolve()
    if dest.exists() or dest.is_relative_to(series):
        raise ValueError('choose an unused output directory outside the private capture')
    protocol_path = series / 'protocol.json'
    protocol = capture.read(protocol_path)
    protocol_sha = capture.sha(protocol_path)
    if protocol['orders'] != ['ABC', 'ACB', 'BAC', 'BCA', 'CAB', 'CBA'] or protocol['first_showcase_block'] != 1:
        raise ValueError('unexpected study orders or showcase selection')
    prepared = (protocol['source']['source_sha256'], protocol['source']['tree'])
    rows, views = {}, {}
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.receipt-inspection-') as tmp:
        stage = Path(tmp) / 'outputs'
        (stage / 'html').mkdir(parents=True)
        (stage / 'patches').mkdir()
        for block in range(1, len(protocol['orders']) + 1):
            for condition in 'ABC':
                run_id = f'block-{block:02d}-{condition}'
                phases = rows[run_id] = {}
                expected = prepared
                withheld_input = False
                for phase in PHASES:
                    directory = series / run_id / phase
                    row = phases[phase] = inspect_phase(directory, protocol_sha, expected)
                    view = export_phase(directory, row, stage, withheld_input)
                    for key in ('patch_withheld', 'html_withheld'):
                        if key in row:
                            print(f'{run_id}/{phase} {key}: {row[key]}', file=sys.stderr)
                    if view:
                        views[run_id] = view
                    if phase == 'refactor':
                        expected = (row['after_sha256'], row['after_tree'])
                        withheld_input = 'patch_withheld' in row
        manifest = dict(protocol_sha256=protocol_sha, example=SAMPLE, first_showcase_block=1, trajectories=rows)
        (stage / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        (stage / 'index.html').write_text(index(rows, 1, views), encoding='utf-8')
        stage.rename(dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('series', type=Path, help='completed private series, checked with the experiment runner')
    parser.add_argument('output', type=Path, help='new directory for the post-study artifacts')
    args = parser.parse_args()
    export(args.series, args.output)
