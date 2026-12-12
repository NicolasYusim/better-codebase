# Evaluate Better Codebase

Run the original four fixture suites locally or in CI. Use Python 3.10+, Git and Node 22.18+ for native TypeScript support.

```sh
python3 evals/harness.py fixtures
python3 -m unittest discover -s tests -v
```

The fast set covers [payment retries](cases/overengineering/payment-retries/README.md), [discount policies](cases/duplication/discount-policies/README.md), [tenant context](cases/architecture/tenant-context/README.md) and [session expiry](cases/testing/session-expiry/README.md). The assertions intentionally miss some behavioral defects. Targeted cases cover a [caller outside the changed file](cases/scope/public-consumer/README.md) and a [previously fixed finding](cases/freshness/resolved-expiry/README.md). The [checkout case](cases/diet/public-checkout/README.md) accepts the shipped original and reduced Diff Diet patches and supplies a separate answer key for each. The public-consumer and freshness cases have independent executable observations in the harness regression tests. Add cases under `cases/<suite>/<name>/` with `repo/`, `README.md` and a grading-only `oracle.json`. A case can provide agent-facing context in `task.md`.

## Capture a review

Each invocation creates a fresh temporary repository with fixture-only history and deletes it after capture. Choose an unused output directory. Use an already authorized host/model and budget. The host may send the review inputs to its configured model service.

```sh
python3 evals/harness.py run --case testing/session-expiry --condition ordinary \
  --host codex --model "$EVAL_MODEL" --seconds 90 --out /tmp/evals/ordinary-1
python3 evals/harness.py run --case testing/session-expiry --condition skill \
  --host codex --model "$EVAL_MODEL" --seconds 90 --out /tmp/evals/skill-1
```

For Claude, use `--host claude --model "$CLAUDE_MODEL"`. Run each condition in fresh sessions for each repeat. Choose the repetition count before observing scores. These local runs are **exploratory/non-blind**. The harness copies fixture sources and only the selected treatment's resources into model input. Answer keys, hidden checks and other raw outputs stay outside. The CLI's filesystem visibility or previously installed skills can still reveal information. To conduct a blind study, independently provision the reviewer on a machine with only the authorized input mounted, enforce filesystem/credential boundaries there, and verify the host's effective tools and plugins. Keep grading on a separate machine.

| Condition | Review inputs and host operation |
| --- | --- |
| `ordinary` | Strong shared review prompt, normal search, source inspection and host tools. |
| `skill` | Shared prompt plus packaged skills and explicit invocation. Graph off. |
| `skill-graph` | Same treatment plus an actual local structural export. Availability failure is recorded as a failed condition. |
| `native` | Codex built-in review of a materialized working diff. Requires `--patch`. The built-in prompt differs. |

Use `--variant original --patch /path/to/original.patch` and `--variant reduced --patch /path/to/reduced.patch` with the same fixture base to compare candidate reviews. Each review receives just that patch applied to the fixture. The `skill-graph` condition runs the [bundled structural extractor](../skills/better-codebase/references/graph.md) locally and captures its normalized graph. Its language coverage depends on the parsers available to the runner. Timings include cold build and bounded in-memory query. A patched run also times a refresh after the working bytes change. A missing timing is unknown.

The Codex adapter uses the CLI's read-only sandbox, JSON events and ephemeral mode. Pass `--reasoning-effort medium` to request that explicit Codex setting. The requested value and host-reported evidence have separate fields. Capture requires exit zero, a successful terminal event for the final turn and an answer matching the CLI's final-message file. Incomplete streams retain their latest available answer, stdout and stderr. A terminal event can omit usage.

The Claude adapter uses print mode with a verbose JSON stream, the Read/Glob/Grep/LSP toolset, no MCP servers, and `dontAsk`. LSP availability depends on the host. These tool profiles differ between hosts. Native Claude PR review assumes a remote PR and is outside these local fixture cases. The host's requested model identifier and any observed model revision are separate fields. [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode) · [Claude CLI reference](https://code.claude.com/docs/en/cli-reference)

`run.json` records status, fixture and skill digests, repository revision, argv, limits, UTC time, usage reported by the host and observed errors. The directory also contains the exact prompt, final response, raw stdout stream, stderr, file digests, and captured fixture bytes. Patched runs include the input patch. Retain the original directory privately, including failed attempts. For publication, review the source and responses for sharing permission and remove local paths, account identifiers and credentials from any shared copies. Append `--recorded /path/to/response.txt` to exercise the pipeline offline. Such records carry `kind: recorded` and have no model telemetry. Ordinary CI uses local fixture and regression tests.

## Mistral Vibe

Run the same fixture, prompt and time limit under `--host vibe`. The adapter creates a temporary Vibe profile for each condition and selects the requested model without changing the user's Vibe configuration. Each prompt includes the fixture path inventory so Vibe can inspect individual files. Patched runs expose the input patch to its read tool. Skill runs supply the staged skills through Vibe's native skill registry, and graph runs also supply the actual graph export.

For an existing local OpenAI-compatible server, pass its served model ID and context length. The default endpoint is `http://127.0.0.1:8080/v1` and default context budget is 32,768 tokens. This mode requires a literal loopback endpoint and passes no provider credentials.

```sh
python3 evals/harness.py run --host vibe --model "$LOCAL_MODEL_ID" --vibe-provider local \
  --vibe-base-url http://127.0.0.1:8080/v1 --vibe-context 32768 \
  --case testing/session-expiry --condition skill-graph --out /tmp/evals/vibe-local-1
```

To evaluate against an authorized Mistral-hosted model, explicitly choose `--vibe-provider mistral --model "$MISTRAL_MODEL_ID"`. This transmits the review inputs to Mistral's API using the caller's existing `MISTRAL_API_KEY`. Only this live hosted condition passes that environment variable. Normal interactive skill installation also works with Vibe's own model and authentication settings. The 0.2.0 verification used a loopback protocol fixture and did not contact the hosted inference service. [Vibe programmatic mode](https://github.com/mistralai/mistral-vibe/blob/v3.2.0/docs/programmatic-mode.md) · [Local providers](https://docs.mistral.ai/vibe/code/cli/offline-models)

Vibe exposes several tool schemas to the model even when CLI tool filters are set. The evaluation profile explicitly denies file writes, edits and shell execution, denies access outside the workspace and supplied resources, and disables MCP, connectors and subagents. Searches requiring a shell are unavailable in this profile. Inspect `trace.jsonl` for each tool decision and `vibe-export/export.json` and its accompanying journal for the effective config, limits, outcomes and recorded usage. The real CLI test reads a fixture, loads a skill, reads the graph and observes denials for attempted writes and a shell command. All server responses are fixed test data. The adapter requires Vibe 3.2 or newer and checks the effective permissions and selected model in the run export. [Vibe tool permissions](https://docs.mistral.ai/vibe/code/safety-approvals-permissions) · [Skill discovery](https://docs.mistral.ai/vibe/code/cli/skills)

```sh
BETTER_CODEBASE_VIBE_CLI=/absolute/path/to/vibe python3 -m unittest discover -s tests -p test_vibe_evals.py -v
```

## Google Antigravity

Select the optional `agy` CLI with `--host antigravity`. It starts a temporary primary agent in plan mode with the sandbox, strict tool permissions and source-inspection tools. Treatment skills are copied into the disposable host profile. Supply an already authorized model available to that installation.

```sh
python3 evals/harness.py run --host antigravity --model "$AGY_MODEL" \
  --case testing/session-expiry --condition skill --seconds 90 --out /tmp/evals/agy-1
```

Use `BETTER_CODEBASE_AGY` to select the CLI if it is outside PATH. A fresh profile does not import personal skills, hooks or cached account data. The CLI may use its native OS keyring. To use file-based Application Default Credentials, explicitly set `AGY_ADC_AUTH=true` and `GOOGLE_APPLICATION_CREDENTIALS` to the authorized file. Set `GOOGLE_CLOUD_QUOTA_PROJECT` and `GOOGLE_CLOUD_LOCATION` if required by the authorized project. The temporary home contains no personal gcloud ADC configuration. Streamed initialization, tool and terminal events are retained, and errors are recorded. The Antigravity CLI recognized the generated native primary agent during local discovery; live model execution and comparative results were not verified. The native diff baseline currently uses Codex. [Antigravity headless CLI](https://antigravity.google/docs/cli/headless/) · [Antigravity authentication](https://antigravity.google/docs/install?tab=cli) · [Antigravity evaluation adapter](host_antigravity.py)

## Score after capture

Give an independent grader the response text, its source snapshot and the answer key, without the host/condition label. Ask the grader to enumerate **every** proposed change including optional cleanups. Use separate graders for disputed or previously unknown findings. The executable scorer verifies provenance, checks quoted source against the captured bytes, and computes counts from the grader's semantic judgments. Grading a proposed check assesses its ability to observe the requirement. A suggestion to run tests alone supplies no evidence of its adequacy.

```sh
python3 evals/harness.py ballot --run /tmp/evals/skill-1 --ballot /tmp/evals/grade.json
# Fill in the independent judgments described below.
python3 evals/harness.py score --run /tmp/evals/skill-1 --ballot /tmp/evals/grade.json
python3 evals/harness.py compare /tmp/evals/ordinary-1 /tmp/evals/skill-1 --out /tmp/evals/comparison.json
```

Ballot, score and compare re-enumerate all regular files in the captured source and hash their bytes. Capture and verification both exclude the technical basenames `.git`, `__pycache__`, `*.pyc` and `.DS_Store` at every level. Symlinks and other special entries among the included paths fail verification. Review inventory covers paths and bytes. The experiment's Git trees also record modes. These checks establish consistency among the retained artifacts. Anyone able to replace the entire capture can also replace its hashes.

The ballot binds the run manifest, source, response and answer-key digests. Original 0.2.0 source inventories still verify. Regenerate historical ballots and scores against the verified capture to add the run-manifest binding. Set `reviewer`, `complete`, `scope_compliant` and `scope_reason`. Fill `judgments` with one record per distinct proposal. A review explaining zero actionable findings can have an empty list. A failed or empty run cannot receive a score.

| Judgment field | Meaning |
| --- | --- |
| `claim_quote`, `reason` | Distinct verbatim proposal from the response, and the grader's reasoning about its mechanism. |
| `verdict` | `match` with an `oracle_id`, `novel`, `false_positive`, or `pending`. |
| `citations` | List of objects with `path` and verbatim `snippet` from the captured fixture. Accept alternative locations demonstrating the same mechanism. |
| `sufficient_evidence`, `evidence_quote` | Boolean credit for evidence actually supplied by the reviewer, supported by source excerpts and quoted from the response. |
| `adequate_verification`, `verification_quote` | Boolean credit and the quoted observable behavioral check when credit is given. |
| `unnecessary_abstraction` | Boolean judgment against the public contract and oracle's rejected alternatives. |
| `independent_reviewer`, `independent_reason` | For a novel confirmed issue, identify a second reviewer and their independent assessment of the source evidence. Unresolved issues stay pending. |

For either patch variant, pass a separately reviewed `--oracle` to **both** ballot and score. A reduced patch may remove an original defect. A scorer must account for that before computing misses. An out-of-oracle finding can be confirmed as novel without inflating oracle recall.

The comparison is a reproducible JSON report with separate per-run counts for detections, misses, false positives, pending and novel claims, sufficient evidence, adequate checks, scope and reported cost. Missing scores stay null. It lists differences in experimental conditions that affect interpretation. For a Diff Diet session, add `--diet /path/to/comparison.json` to compare with both corresponding patch variants. The report verifies their patch digests and complete Git trees against the Diff Diet session and carries the requirement checks, baseline failures, decision reasons, candidate snapshots and limitations. Inspect contract preservation and regressions before patch size.

The recorded-response regression exercises a real first-party graph build, bounded query and refresh on a patched Python fixture. Ruby graph integration was also exercised with Ruby and Ripper. The integration checks evidence fingerprints and reverse impact on an unchanged public caller. Run these independently with `python3 -m unittest discover -s tests -p test_evals.py -v` and `python3 -m unittest discover -s tests -p test_ruby_graph.py -v`.

The [0.2.0 compatibility record](results/0.2.0-compatibility.md) documents the host startup failure and the fixture fingerprint. There are no completed paired live scores for 0.2.0. A [result template](results/template.md) is available for publishing independently reviewed experiments.

## Reproduce the patch comparison offline

Generate a fresh session with `python3 examples/diff-diet/replay.py /tmp/evals/checkout`. Use your authorized host for live runs, or exercise the comparison with explicitly recorded responses as below. The loop supplies a smoke-test string without making any model calls.

```sh
for variant in original reduced; do
  echo 'Recorded pipeline exercise' > "/tmp/evals/checkout/$variant.txt"
  python3 evals/harness.py run --case diet/public-checkout --condition native \
    --host codex --model recorded --variant "$variant" \
    --patch "/tmp/evals/checkout/session/$variant.patch" \
    --recorded "/tmp/evals/checkout/$variant.txt" --out "/tmp/evals/checkout/$variant"
done
python3 evals/harness.py compare /tmp/evals/checkout/original /tmp/evals/checkout/reduced \
  --diet /tmp/evals/checkout/session/comparison.json --out /tmp/evals/checkout/compared.json
```


## Supermarket Receipt 0.2.1

Use the [dedicated runner and setup](experiments/supermarket-receipt/README.md) for the three-stage refactoring study. It retains actual patches, independent behavior gates and neutral follow-up outcomes for the six counterbalanced blocks. With 180 seconds for review, all 18 trajectories started. Seven passed the full sequence (A 6/6, B 1/6, C 0/6). Eleven reviews reached the deadline. The original read-only review harness remains available for its existing fixtures. [Study results and data index](results/0.2.1-supermarket-receipt/README.md)

The separately frozen repeat increased the review deadline to 600 seconds for every arm. All 18 refactors and neutral HTML tasks passed. Each exact patch can be replayed from the fixture, and the gallery renders the same receipt through all 18 implementations. [Second study and reproduction](results/0.2.1-supermarket-receipt-review-600/README.md) · [Inspect the patches and receipts](results/0.2.1-supermarket-receipt-review-600/outputs/index.html)

## DiagramPrinter 0.2.1

Six blocks use the same 600-second review, 600-second refactor and 300-second neutral follow-up budgets as the second Supermarket Receipt study. The fixture is the Python implementation from the upstream `with_tests` branch. The neutral feature previews a print route and its source and destination in HTML, without submitting a print job. All 17 eligible follow-ups passed both on their refactored trees and on the original fixture with the identical patch. [Setup and commands](experiments/diagram-printer/README.md) · [Results](results/0.2.1-diagram-printer/README.md) · [Patch and preview gallery](results/0.2.1-diagram-printer/outputs/index.html)

## Shared-review blind refactoring comparison

Ordinary Sol, the previous Better Codebase and the guide with a final diff check each produced six refactors per kata. The same review was supplied within each kata and the graph was off throughout. All 36 patches passed. Twelve anonymously presented blocks produced 11 valid primary rankings. The new guide beat the old guide 4–1 on Supermarket Receipt and lost 2–4 on DiagramPrinter. A separately sealed supplemental judgment favored the new guide in the remaining receipt block. [Design and local replay](experiments/refactor-diff-check/README.md) · [Results, rankings and patches](results/refactor-diff-check/README.md)

## 0.2.2 checkout and maintenance studies

Replay [six Diff Diet decisions](../README.md#replay-the-demo), reproduce the [review cost breakdown](results/0.2.2-review-cost.md), or prepare the [six-item pricing task](experiments/six-for-amount/README.md). Only the explicit live study command starts new model sessions.
