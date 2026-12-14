# Suggested release copy

## Short post

Two four-line patches. Both passed. One let checkout return a negative price.

Flag the gap. Test −1. Then see why Diff Diet still checks a previous input when the next patch arrives.

https://nicolasyusim.github.io/better-codebase/#experiment

## Engineering post

If a later patch fails a test, is the earlier “accepted” patch still safe to apply?

Consider a guard that rejects −1 and zero. It passes today's test. A follow-up fails for −2. Tomorrow the active test switches back to −1.

Diff Diet keeps the counterexample and replays previously passing declared inputs, too. A timeout leaves an unfinished check. Diff Diet can rerun the earlier selection with the missing input, even if the agent has used every proposal. The check budget still applies.

The 0.3.1 study tested replay with 12 deliberately faulty selections and 12 correct controls. Rechecking blocked every seeded regression and retained every correct control. These are small constructed cases. In your project, the outcome still depends on the checks you choose.

See the recorded checkout example and the tests behind it.

https://nicolasyusim.github.io/better-codebase/
https://github.com/NicolasYusim/better-codebase/tree/v0.3.1/evals/results/0.3.1-retention

## Newsletter

Better Codebase helps coding agents review a change, trace its callers and compare smaller patches against independent checks. Diff Diet keeps additional verified inputs, retries unfinished cases and checks the current inputs before application. Explore the interactive replay, five short films and seven practical guides. Available for Codex, Claude Code, Mistral Vibe and Google Antigravity under the MIT license.

https://github.com/NicolasYusim/better-codebase

## When sharing the slides and film together

The slides show the first bug. A zero-only guard turns −1 item into a price of −2. The film moves to a later guard that handles −1 and zero but turns −2 items into a price of −4. Diff Diet keeps earlier declared cases in the next comparison, including ones that passed.

## A real code review

28 tests passed. An empty list became `[None]`.

For Better Codebase 0.3.3 we revisited a historical more-itertools change with the skill installed in Codex. One guided session found the extra item and proposed the same one-line change the maintainers had already shipped. Try the independent replay on the original and repaired code.

https://github.com/NicolasYusim/better-codebase/tree/v0.3.3/evals/results/0.3.3-more-itertools
