# Suggested release copy

## Short post

Two four-line patches. Both passed. One let checkout return a negative price.

Try −1, flag the gap and see what happens when the next test forgets the failing input.

https://nicolasyusim.github.io/better-codebase/#experiment

## Engineering post

If a later patch fails a test, is the earlier “accepted” patch still safe to apply?

Consider a guard that rejects −1 and zero. It passes today's test. A follow-up fails for −2. Tomorrow the active test switches back to −1.

Better Codebase 0.3.2 keeps that counterexample and tracks additional verified inputs. A timeout leaves an unfinished check. Diff Diet can rerun the earlier selection with the missing input, even if the agent has used every proposal. The check budget still applies.

The previous release tested this with 12 deliberately faulty selections and 12 correct controls. Rechecking blocked every seeded regression and retained every correct control. These are small constructed cases. In your project, the outcome still depends on the checks you choose.

See the recorded checkout example and the tests behind it.

https://nicolasyusim.github.io/better-codebase/
https://github.com/NicolasYusim/better-codebase/tree/v0.3.1/evals/results/0.3.1-retention

## Newsletter

Better Codebase helps coding agents review a change, trace its callers and compare smaller patches against independent checks. Version 0.3.2 keeps additional verified inputs, retries unfinished cases and checks the current inputs before application. Explore the interactive replay, five short films and seven practical guides. Available for Codex, Claude Code, Mistral Vibe and Google Antigravity under the MIT license.

https://github.com/NicolasYusim/better-codebase
