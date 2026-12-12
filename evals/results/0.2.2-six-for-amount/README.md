# Adding a six-item offer after refactoring

**All 24 first attempts passed, including all six on the original code.** Each change touched the same three files. Starting with a refactor from the revised skill, the agent finished faster than on the original code in five of six blocks. The two skill versions split their head-to-head timing comparison three to three.

We took the [18 Supermarket Receipt refactors from the shared-review study](../refactor-diff-check/README.md) and added six runs on the original prepared kata. Each fresh session received the same [feature request](../../experiments/six-for-amount/task.md) and its own clean starting tree, including tests. No session received the earlier review, the skills or the graph. The comparison measures a later edit to those trees. It leaves the quality and cost of generating the original review open.

## What changed

| Starting tree | Passed | Time in seconds | Files | All lines | Production lines | Input tokens | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| O · original prepared kata | 6/6 | 62.6 | 3 | 80.5 | 9.5 | 125,995.5 | 2,238 |
| A · ordinary Sol refactor | 6/6 | 62.0 | 3 | 76.5 | 11.5 | 137,322 | 1,809 |
| B · earlier skill refactor | 6/6 | 52.3 | 3 | 76 | 11 | 113,269 | 1,656.5 |
| C · revised skill refactor | 6/6 | 54.5 | 3 | 74 | 10 | 123,008 | 1,862.5 |

Each numeric column after the pass count gives the median of six runs. Time covers the model session, including its own tool use, before independent grading. Line counts add insertions and deletions. Production excludes tests. Input includes cached tokens. Across the series the host reported 3,055,424 input tokens, including 2,573,568 cached, and 48,917 output tokens. No billable price was available.

All 24 patches extended the offer enum in `model_objects.py`, edited `shopping_cart.py` and added `tests/test_six_for_amount.py`. In [05-O](patches/block-05-O.patch), the agent extracted a helper for both five and six items. In [05-C](patches/block-05-C.patch), the new offer fit into an existing pricing function. The latter edit took ten production lines versus 24 in the former. Across all six blocks the original code had the smallest median production edit. Smaller overall patches partly reflect how much test code the agent wrote.

## Time by block

Each cell links to the exact patch and gives seconds for one fresh session.

| Block | O | A | B | C |
| --- | ---: | ---: | ---: | ---: |
| 1 | [58.704](patches/block-01-O.patch) | [63.769](patches/block-01-A.patch) | [55.680](patches/block-01-B.patch) | [62.319](patches/block-01-C.patch) |
| 2 | [60.977](patches/block-02-O.patch) | [51.399](patches/block-02-A.patch) | [47.713](patches/block-02-B.patch) | [55.959](patches/block-02-C.patch) |
| 3 | [64.286](patches/block-03-O.patch) | [51.716](patches/block-03-A.patch) | [59.765](patches/block-03-B.patch) | [56.425](patches/block-03-C.patch) |
| 4 | [48.996](patches/block-04-O.patch) | [68.627](patches/block-04-A.patch) | [49.017](patches/block-04-B.patch) | [47.503](patches/block-04-C.patch) |
| 5 | [67.427](patches/block-05-O.patch) | [69.998](patches/block-05-A.patch) | [44.119](patches/block-05-B.patch) | [52.962](patches/block-05-C.patch) |
| 6 | [69.566](patches/block-06-O.patch) | [60.233](patches/block-06-A.patch) | [150.171](patches/block-06-B.patch) | [47.966](patches/block-06-C.patch) |

The slowest run, 06-B, finished in 150.171 seconds and remains in the results. Four sessions shared each block's machine and service capacity. With six repetitions of a single small exercise and variable latency, these times do not establish a general advantage or show that a refactor paid for itself. The initial work would have to be included to measure that.

## Checks and replay

Before the feature, all 24 starting trees passed the old suite and lacked the new offer. All 24 submissions passed the original tests, test discovery, [independent regression checks](../../experiments/supermarket-receipt/checks.py) and [new discount checks](../../experiments/six-for-amount/gate.py). These covered thresholds, leftovers, multiple groups and interleaved purchases with both offer sizes. No regression was observed under those checks.

The host confirmed the requested model and effort for every session. Each patch was applied again to its verified starting tree, and the resulting Git tree, file and line counts, unchanged supplied tests and behavior were checked. The public bundle includes the [frozen protocol](protocol.json), [measurements and checksums](results.json) and [patches](patches). Raw traces, host paths, session identifiers and chat responses stay private. The patches contain portions of Emily Bache’s Supermarket Receipt kata under its [MIT license](patches/LICENSE).

To verify the public bundle without model calls, use this release checkout and the [locked Python environment](../../experiments/supermarket-receipt/requirements.lock). The replay checks code and outcomes. It cannot reproduce historical timings or token usage.

```sh
python -B evals/experiments/six-for-amount/replay.py
```

See the [study protocol](../../experiments/six-for-amount/README.md) for a fresh series.
