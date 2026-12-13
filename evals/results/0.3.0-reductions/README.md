# Can agents remove unnecessary edits?

**All 18 answers passed the held-out examples.** Every group had a median change of two production lines in one file. The ordinary group changed one caller by adding a blank line. A request for a minimal diff and the Diff Diet treatment both left every caller unchanged. This exercise found no median size advantage for Diff Diet.

| Six tasks per group | Ordinary | Minimal diff | Diff Diet |
| --- | ---: | ---: | ---: |
| Public and held-out examples passed | 6/6 | 6/6 | 6/6 |
| Unnecessary caller edits | 1 | 0 | 0 |
| Median changed files | 1 | 1 | 1 |
| Median additions plus deletions | 2 | 2 | 2 |
| Median Codex wall time, seconds | 12.26 | 11.26 | 12.51 |
| Median local verification, seconds | 1.36 | 0.93 | 11.08 |
| Median input tokens | 14,986 | 14,987 | 15,015 |
| Median output tokens | 63 | 69 | 70 |

## Design

The [runner](../../experiments/reduce_patch.py) supplied each fresh Codex CLI session with two files before and after a working but verbose proposal. The proposal adds a forwarding helper and changes a caller unnecessarily. Three Python tasks cover discounts, retry delays and stock. Three TypeScript tasks cover shipping, pagination and billing. Each has two public examples and three held-out cases. Each treatment ran once per task. Rotating order put each treatment in each position twice.

All sessions used read-only mode, a structured answer and the CLI default model. The exact model revision was not pinned. The prompts asked for a finished change, a minimal change or a challenged Diff Diet reduction. The last treatment pairs a short prompt with the actual 0.3.0 runtime on the host. The agent did not interactively invoke an installed skill. The host captured the proposed checkout, checked the reduction against the public examples, and applied the selected tree. All six reductions were accepted. No correct reduction was rejected. No submitted answer triggered a hidden failure, so this study cannot estimate regression detection.

Codex time includes CLI startup. Local time includes temporary Git setup and scoring in all arms, plus capture, independent checks and application in the last arm. The local runs shared resources with other release checks. These times describe this run only. TypeScript was executed with Node's type stripping. There was no separate type check. A changed caller is a proxy for unnecessary work only on these fixtures. The sample is small and the changes are synthetic.

## Reproduction

Inspect the [candidate code and recorded metrics](results.json) before executing it. Run from the project root with Git, Python 3.10+ and Node.js 24. The replay executes each candidate in a disposable checkout, verifies its recorded patch digest, and repeats the checks without making model calls.

```sh
python3 -B evals/experiments/reduce_patch.py replay
```

To collect another series, provide a new private directory outside the repository. This consumes up to 18 Codex sessions. Review the generated source before scoring it. Keep events, errors and original responses private. The published data contains the two candidate files, treatment, timing, aggregate token counts and replay scores.

```sh
python3 -B evals/experiments/reduce_patch.py collect "$PRIVATE"
# Inspect every answer.json before executing any of it.
python3 -B evals/experiments/reduce_patch.py score "$PRIVATE"
```
