# DiagramPrinter three-condition study

Six blocks run ordinary Sol (A), Better Codebase with its graph disabled (B), and Better Codebase with its Python graph enabled (C). The orders are ABC, ACB, BAC, BCA, CAB and CBA. The unit of observation is one review, its own refactor and a neutral HTML print-preview follow-up on the accepted tree. The first block is the prespecified showcase. [Pinned Python fixture and provenance](../../cases/refactoring/diagram-printer/README.md) · [Review](prompts/review.md) · [Refactor](prompts/refactor.md) · [Preview](prompts/followup.md)

## Protocol

- Use a fresh Codex profile and one GPT-6.2-Sol medium session for each phase. Allow 600 seconds for review, 600 for refactoring, 300 for the neutral preview and 300 for each independent automated grade. Run all 18 scheduled trajectories sequentially. Record failures and conditional skips, with one attempt per phase. Include arm-specific setup in the phase deadline.
- Start each review from the same fixture. Protect source, HEAD and index. Supply the skill collection only to B and C. For C, cold-build the graph, require extracted inputs, nodes and edges, and record an organizer dependency query for `DiagramPrinter`. Record participant commands separately. Partial static coverage and unresolved calls limit the interpretation.
- Give the refactoring session its own completed review and original treatment. Accept changes to `diagram_printer.py` and `physical_printer.py`, new implementation files and new tests. Protect every other original fixture file. Run the eight upstream pytest tests, full pytest discovery and the [independent checks](checks.py) in disposable project copies. Freeze captures before acceptance; apply each binary patch independently to its before tree.
- Give the neutral follow-up the accepted refactor and the same feature specification for all arms. Grade completed reviews in fresh sessions using the [bounded source oracle](../../cases/refactoring/diagram-printer/oracle.json) and [rubric](prompts/grader.md). Record rejected automatic grades separately from correctness and retain their original response.
- Bind the fixture, new prompts, independent checks, dependency lock, skills, shared study adapters and CLI version with a content manifest before live calls. The repository revision in the protocol denotes the existing base commit. The implementation digest also covers uncommitted study files. The preflight probes filesystem grants, runs the public DiagramPrinter tests from a scratch copy under real review permissions and completes a separate neutral live evidence workflow. Participant traces and account-specific paths stay in the private series directory.
- The shared host supplies the observed model ID and effective reasoning effort. Monetary cost and model revision remain unknown when the CLI does not report them. A cross-arm preference is a post-study judgment about these patches on one kata.
- Compare submitted refactors and print previews within each block and replay the HTML change on the clean upstream tree. The [maintainability comparison criteria](comparison.md) define how to record missing alternatives, portability and close decisions.

## Run from the repository root

The installed pytest and ApprovalTests versions are pinned by the same environment lock used in the receipt study. Use new output directories and record the installed interpreter, CLI version and complete dependency list in the protocol.

```sh
python3 -m venv /tmp/diagram-study-venv
PY=/tmp/diagram-study-venv/bin/python
STUDY=evals/experiments/diagram-printer
OUT=.local-evals/diagram-series-01
"$PY" -m pip install -r evals/experiments/supermarket-receipt/requirements.lock
"$PY" -B "$STUDY/run.py" acceptance --out .local-evals/diagram-baseline
"$PY" -B "$STUDY/run.py" preflight --out .local-evals/diagram-preflight
"$PY" -B "$STUDY/run.py" freeze --preflight .local-evals/diagram-preflight --out "$OUT"
"$PY" -B "$STUDY/run.py" live --out "$OUT"
"$PY" -B "$STUDY/run.py" verify --out "$OUT"
"$PY" -B "$STUDY/run.py" grade --out "$OUT"
"$PY" -B "$STUDY/run.py" aggregate --out "$OUT"
"$PY" -B "$STUDY/run.py" publish --out "$OUT" --dest /tmp/diagram-local-index
```

Run `acceptance --followup --source PATH --out NEW_DIRECTORY` for a saved preview. The `publish` subcommand writes a redacted local directory. Check phase and grade statuses even if a grading attempt fails validation. The runner preserves that attempt and the independent outcome of its trajectory.
