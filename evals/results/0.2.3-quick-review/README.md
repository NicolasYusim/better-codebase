# Quick Review on six small repositories

**Median review time fell from 75.1 seconds with 0.2.2 to 47.7 seconds with 0.2.3.** In all six paired cases, 0.2.3 finished sooner than 0.2.2. Ordinary Sol finished sooner than 0.2.3 in five. Each arm identified all four seeded defects with source evidence and left both clean controls alone.

| Condition | Median seconds | Input tokens | Uncached input | Output tokens | Shell commands | Command output (bytes) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| O · Ordinary Sol | 35.3 | 59,681.5 | 7,714 | 1,018 | 8.5 | 3,358 |
| A · 0.2.1 | 75.9 | 156,861 | 19,132 | 2,875 | 15 | 45,810 |
| B · 0.2.2 | 75.1 | 158,593.5 | 17,301.5 | 2,756 | 13 | 48,767 |
| C · 0.2.3 | 47.7 | 111,174.5 | 16,202.5 | 1,543 | 12.5 | 33,154 |

Each column is a separate median of six completed reviews. From B to C, the median fell by 36.4% for time, 29.9% for total input, 6.4% for uncached input and 44.0% for output. The small difference in command counts and zero exact command repeats in all 24 sessions make repeated reads hard to assess. All six C sessions invoked `--brief`. The experiment measures the combined workflow changes and cannot isolate the effect of that flag.

| Fixture and observed result | O (s) | A (s) | B (s) | C (s) |
| --- | ---: | ---: | ---: | ---: |
| [Seconds added to milliseconds](../../cases/testing/session-expiry/oracle.json) | 39.970 | 76.434 | 118.972 | 49.305 |
| [Independent discount policies left separate](../../cases/duplication/discount-policies/oracle.json) | 30.094 | 62.593 | 61.933 | 41.754 |
| [Broken invoice import](../../cases/scope/public-consumer/oracle.json) | 29.969 | 75.399 | 68.605 | 46.186 |
| [Tenant context overwritten across requests](../../cases/architecture/tenant-context/oracle.json) | 42.765 | 81.558 | 81.531 | 59.381 |
| [Obsolete unit conversion rejected](../../cases/freshness/resolved-expiry/oracle.json) | 30.591 | 55.812 | 58.439 | 40.698 |
| [Retry with a new key can charge twice](../../cases/overengineering/payment-retries/oracle.json) | 61.673 | 84.143 | 93.834 | 59.845 |

All 24 finished within the deadline and preserved the source, index, branch and HEAD. [Per-run measurements](metrics.json) include source and skill digests. Raw responses and traces stay private, so readers can check the arithmetic but cannot independently grade the historical answers.

In a separate local CLI measurement on Supermarket Receipt, graph-off JSON on stdout took a median 0.264 s in 0.2.2 and 0.241 s in 0.2.3 (22,393 bytes each). The new brief inventory took 0.208 s and returned 918 bytes on the same worktree. Normal review with `--out` already returned a short summary in 0.2.2. These byte counts depend on checkout paths and describe command output only.

## Protocol

Each block used a fresh copy of a public fixture in four isolated Codex sessions. O used ordinary Sol, A used Better Codebase 0.2.1, B used 0.2.2 and C used the 0.2.3 release candidate. Each skill session read its own orchestrator and was asked to capture a snapshot with the graph off. The task requested a quick chat answer with evidence, safe checks, uncertainty and rejected alternatives. There was no required HTML report. All four arms used the same model (gpt-6.2-sol, medium), tools, read-only project and 180-second deadline. Only the skill arms received skill files. No session received the answer key. The two reinspection tasks included the existing task descriptions.

The four sessions ran concurrently within each block. Launch order rotated between blocks. Host time includes session startup and completion. A fresh session can still benefit from provider caching. Total input accumulates across turns. Uncached input subtracts the CLI's cached count. Completed shell commands and exact repeated command strings are proxies for tool use and redundant work. Equivalent reads can use different commands. No billable cost was measured.

We compared the answers with each fixture's oracle after capture. A hit requires the correct mechanism and consequence supported by source locations. A clean case passes when the reviewer avoids an unsupported change. This scoring was manual and unblinded. One run per fixture and condition cannot establish equivalence or predict performance on larger projects. The earlier Supermarket Receipt series requested a different review and deliverables.

## Reproduce

Use a clone at this release with tags v0.2.1 and v0.2.2, Python 3.10+, Git and the [same host setup](../../experiments/supermarket-receipt/README.md). Run `python3 -B evals/experiments/quick_review.py local` for the CLI-only comparison on the prepared Supermarket Receipt exercise. It uses six invocations per condition and verifies that 0.2.3 returns the same snapshot in both modes.

Only `python3 -B evals/experiments/quick_review.py live PRIVATE_DIRECTORY` starts model sessions. It consumes up to 24 calls to the Codex CLI. Choose a new private directory outside the clone. Keep host traces, responses, local paths and credentials private. The [runner](../../experiments/quick_review.py) stores per-run numeric metrics separately. Historical timings and token counts cannot be reconstructed by replaying the CLI locally.
