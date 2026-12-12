# The next discount

Does a prior refactor make it easier to add a six-item offer while keeping the five-item one? Start with the prepared Supermarket Receipt program (O) and the [18 shared-review refactors](../../results/refactor-diff-check/README.md) from ordinary Sol (A), the earlier skill (B) and the revised skill (C). Those letters differ from the graph experiment. These are starting trees, not instructions to the new implementers.

## Design

Run six blocks with one fresh session per starting condition in each block. Use the same [task](task.md), [common environment](../supermarket-receipt/prompts/common.md), model and medium effort, no prior conversation, review, skills or graph. Launch the four independent tasks in each block together, with a 300-second budget per model call, one attempt and no retries. Preserve the tests supplied by the earlier refactors. They are part of what the next maintainer inherits. Shared machine and service load limit time comparisons.

Count first attempts passing every gate out of six planned per condition. Record missing sessions separately. Require a completed model turn, stable Git state, a nonempty replayable patch, unchanged supplied tests and fixtures, upstream tests, discovery, [independent regression checks](../supermarket-receipt/checks.py) and the [new rule](gate.py). Check the threshold, remainders, repeated groups, a different offer price and interleaved scans with both discounts. Keep model wall time, input tokens (including cache), cached input and output separate. Count files and inserted plus deleted lines including tests. Missing usage stays unknown. Report failures before comparing sizes and medians within successful blocks. The control permits a comparison with direct feature work. It does not recover the cost of the prior refactor.

## Reproduce

Install the [locked dependencies](../supermarket-receipt/requirements.lock) in a disposable environment. Use Git with SHA-1 fixture support. Set `SERIES` to a new private directory outside the repository. Preparation verifies each starting patch and resulting Git tree and runs all baseline checks without calling a model.

```sh
STUDY=evals/experiments/six-for-amount/study.py
python -B "$STUDY" prepare "$SERIES"
```

The next command uses an authenticated Codex CLI and can spend quota on up to 24 sessions. It uses the [isolated host](../supermarket-receipt/host.py) with the model and effort recorded in the prepared protocol. Stop if a whole block fails. Inspect the captured code before running it in an isolated environment with no personal credentials.

```sh
python -B "$STUDY" live "$SERIES"
python -B "$STUDY" score "$SERIES"
```

Keep the private directory, including prompts, account telemetry, local paths and raw responses, out of public artifacts. Check the replayed patches and review any proposed results separately before publication.
