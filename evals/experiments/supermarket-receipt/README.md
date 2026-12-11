# Supermarket Receipt three-condition study

The unit of observation is a trajectory on one small Python kata. Review and refactor use fresh Codex CLI sessions. Each refactor receives only its own completed review, under its original treatment. A passing refactor admits a fresh, neutral session to implement the upstream HTML receipt feature.

| Arm | Review and refactor inputs |
| --- | --- |
| A | Shared task, project and tools, ordinary workflow |
| B | A plus Better Codebase 0.2.1, direct observations, reports and recheck with graph off |
| C | B with bounded local Python graph extraction and queries enabled |

Pairs measure the whole workflow. A–B adds the skill, B–C adds graph availability and A–C combines them. Six repetitions measure variability on this example. The first block is the prespecified showcase. The main result uses every planned trajectory.

## Frozen design

- Run ABC, ACB, BAC, BCA, CAB, CBA on one host, sequentially. Keep all 18 trajectory slots. Each gets at most one attempt per phase. Count failed or incomplete reviews and skipped follow-ups with reasons. A timeout gets no retry. Preserve an interrupted series and its raw captures.
- Use Codex CLI with GPT-6.2-Sol, explicit medium effort, fresh profiles, subagents and external services disabled. Record the catalog and host-originated turn settings. The endpoint does not supply a model revision or a monetary price. Write unknown usage/cost as null. No fixed token or tool quota is asserted.
- For the second series give review 600 seconds, refactor 600 seconds and follow-up 300 seconds. The first series used 180 seconds for review. Start the model deadline before condition-specific setup. Record model, graph preparation, query, independent checking and end-to-end time separately. The independent acceptance checks run after the captured solution is frozen.
- Keep review source, index and HEAD stable. Supply scratch outside the source to all arms. In edit phases allow project and scratch writes. Supply the complete skill collection only to B/C. Accept a partial graph if it contains extracted inputs, nodes and edges. Capture graph provenance, coverage and limitations. Inspect participant command traces separately from organizer-issued setup queries. The presence of a graph does not establish that the participant consulted it.
- Give the neutral follow-up only the refactored project, common local tools, public tests and the same HTML specification. The required entry point is `html_receipt_printer.HtmlReceiptPrinter().print_receipt(receipt)`. Keep actual check files and previous run transcripts outside the participant workspace. The upstream README already describes the feature.
- Preserve both byte inventories, Git trees, modes and a full binary patch with additions/deletions, including incomplete attempts. Replay on the recorded before snapshot. Verify protected tests/assets and independent checkout, receipt and printing requirements before opening the follow-up. A justified empty patch may pass. Independent checks are run on disposable copies. Currency tolerance is absolute 1e-9 for raw floats. Exact text expectations and parsed visible HTML content are independent of candidate code.
- Grade after outcomes are frozen. Use a separate fresh Sol medium session, sanitized materials, the bounded source oracle and the [grading rubric](prompts/grader.md). Report correctness separately from code structure, explanation and usability. Allow 300 seconds per grader attempt. The assessor is automated; language or code choices can reveal treatment. Distinguish tested filesystem visibility from a guarantee of blinding. Include separate grader expense.
- Verify SHA-256 content inventories plus Git tree and patch replay. Inventory excludes `.git`, `__pycache__`, `*.pyc` and `.DS_Store` by basename. Live experiment workspaces additionally omit ApprovalTests’ .approval_tests_temp and .pytest_cache when materializing a source snapshot. Verification checks the saved copy itself. These checks detect inconsistency among saved artifacts. Raw captures remain private because a CLI trace can contain profile paths and host identifiers.

## Reproduce

Run from the Better Codebase checkout. Keep the same installed Codex CLI and Python as the frozen protocol to replay inference. Login through Codex normally. A successful neutral live workflow and a new output directory are required for each new series. Deterministic repository CI never invokes the live commands.

```sh
python3 -m venv /tmp/receipt-study-venv
PY=/tmp/receipt-study-venv/bin/python
STUDY=evals/experiments/supermarket-receipt
OUT=.local-evals/receipt-series-02
"$PY" -m pip install -r "$STUDY/requirements.lock"
"$PY" -B "$STUDY/run.py" --help
"$PY" -B "$STUDY/run.py" acceptance --out .local-evals/review600-acceptance
"$PY" -B "$STUDY/run.py" preflight --out .local-evals/review600-preflight
"$PY" -B "$STUDY/run.py" freeze --preflight .local-evals/review600-preflight --out "$OUT"
"$PY" -B "$STUDY/run.py" live --out "$OUT"
"$PY" -B "$STUDY/run.py" verify --out "$OUT"
"$PY" -B "$STUDY/run.py" grade --out "$OUT"
"$PY" -B "$STUDY/run.py" aggregate --out "$OUT"
"$PY" -B "$STUDY/run.py" publish --out "$OUT" --dest /tmp/receipt-redacted-index
```

For a single saved follow-up, run `run.py acceptance --html --source "$OUT/block-01-A/followup/after" --out /tmp/receipt-followup-check` with the same interpreter. The pinned [fixture and preparation patch](../../cases/refactoring/supermarket-receipt/README.md) document the upstream correction. The first-party runner freezes hashes of the implementation, all skills, prompts, fixture, independent checks and rubric in protocol.json. Original traces, source copies, patches, checks and grades stay in the series directory.
