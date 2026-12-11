# Validation of the ten-minute review series

The canonical fixture, all skills, independent tests and prompts have the same hashes as in the first series. The fixture revision, deadlines and input hashes are in the [frozen protocol](frozen-protocol.json).

| Check | Observed result |
| --- | --- |
| Preflight | Neutral live workflow completed; review preserved the fixture, index and HEAD; graph-off report and recheck passed; the shell canary was denied. |
| Delivered settings | All 54 participant phase records have the expected host-sourced Sol medium settings and phase budgets. |
| Inputs handed to sessions | All 18 refactors received their own review text. All 18 neutral follow-ups started on the accepted refactor tree with the same prompt bytes as the earlier series. |
| Frozen capture verification | All 54 phase records, file manifests, Git trees and patches verified. All 18 read-only reviews preserved the original tree. |
| Acceptance | 18 refactors and 18 HTML changes passed the upstream tests, candidate test discovery, independent checks and protected-file checks. |
| Standalone replay | Applied the 36 distributed patches in order to 18 clean fixture copies and reproduced every expected file inventory and Git tree. All 36 acceptance checks passed again. |
| Receipt gallery | Chromium Headless opened 19/19 pages offline from a relocated directory with spaces and Cyrillic characters. All 73 links resolved. All 18 receipts showed the expected items, quantities, prices, discount and 4.00 total. The three first-block receipts rendered side by side. The expandable HTML source matched the saved UTF-8 string in all 18 cases. |
| Gallery export screening | Checked all 74 export files for private path/identifier patterns, and all 36 patch checksums. No patch or preview was withheld. |
| Independent grading | All 18 fresh sessions returned. Seventeen assessments passed the evidence validator; the 02-C assessment failed the rule for verbatim, unique review quotations. Its original response and hash are retained. |
| Repository and local data export | At the end of the series, the repository checker passed, all 22 public data-index checksums matched their files, and all 170 local links in the result Markdown resolved. |
| Local repository regression suite | 85/85 tests passed with the installed TypeScript, Ruby and Vibe integrations enabled. All four offline fixture suites passed. |

The two series ran sequentially on one host. The results cover the study runs. CI matrix jobs were outside their scope. The system returned no model revision, USD prices or per-operation attribution of model reasoning time. [Delivery audit](delivery-audit.json) · [Preflight summary](comparison-protocol.json)

## Reproduce the supplementary checks

Two additional checks used the distributed patches after the code comparison. Both started from the pinned prepared fixture. The results are reported with the [six block decisions](README.md#patch-selections-by-block).

- For the pooled refactor tests, apply each refactor patch to a separate fixture copy. Collect its added test module under a unique name per block and condition. Run the resulting 38 test methods on the fixture and on all 18 refactored trees. All 19 trees passed every method.
- For the HTML check, apply each follow-up patch directly to a fresh fixture copy. Run the frozen `run.py acceptance --html --source <copy> --out <new-log-directory>` command, then render the gallery's `SAMPLE` receipt and compare the returned UTF-8 bytes to that run's `outputs/html/block-XX-Y.txt`. All 18 patches applied, passed acceptance and matched their recorded bytes. [Gallery sample and renderer](inspect_outputs.py) · [Patch and output hashes](outputs/manifest.json)

Use the frozen experiment's Python environment. The first three commands use the retained private captures; the last command needs only the repository and the public patch bundle. Choose unused output locations.

```sh
PY=/tmp/receipt-study-venv/bin/python
RUN=evals/experiments/supermarket-receipt/run.py
RESULT=evals/results/0.2.1-supermarket-receipt-review-600
SERIES=.local-evals/receipt-series-02
"$PY" -B "$RUN" verify --out "$SERIES"
"$PY" -B "$RESULT/audit_protocol.py" .local-evals/receipt-series-01 "$SERIES"
"$PY" -B "$RESULT/inspect_outputs.py" "$SERIES" /tmp/receipt-gallery-new
"$PY" -B "$RESULT/replay.py" --out /tmp/receipt-replay-new
```

Local verification logs are retained under `.local-evals/`.

| Log | SHA-256 |
| --- | --- |
| `review600-verify.log` | `0e34206dddf11055c6309db6d25fa27f04673547448beb25e75dbc343f45d69e` |
| `review600-replay.log` | `78d32972f6b350d1d3ef2d9bf5541d32c9e479a82cfb71146416d7dbdd26a96e` |
| `review600-final-repo.log` | `0c6f9c1177b2645de287c822e69ac39f6acdc5b513042638ddaeef355db4e373` |
| `review600-final-tests.log` | `0b361de62358baa6aa0dac9dafd1cd7e07800139a6a36abba30aefc27ea6199e` |
| `review600-final-fixtures.log` | `087a2dd8345acc96f60ccefb02305ffe052656e852497e0ff23d0dc3f6411586` |
