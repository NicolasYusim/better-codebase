# Better Codebase 0.2.1 on Supermarket Receipt

All 18 planned trajectories started on the same host. Under the frozen phase deadlines, ordinary review reached an accepted refactor and HTML receipt in **6/6**, Better Codebase with the graph disabled in **1/6**, and Better Codebase with the graph enabled in **0/6**. Eleven reviews ran out of time. Every refactor that reached the independent gates passed, and all seven eligible HTML follow-ups passed. [Full results](data/report.md) · [Machine-readable results](data/summary.json)

| Condition | Started / planned | Review completed | Refactor gates / planned | Joint success / planned | HTML gates / eligible | Phase wall time, summed | Observed input / output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A · ordinary | 6/6 | 6 | 6/6 | 6/6 | 6/6 | 1,994.3 s | 3,151,909 / 77,868 |
| B · skill, graph off | 6/6 | 1 | 1/6 | 1/6 | 1/1 | 1,372.0 s | ≥3,432,681 / ≥53,312 |
| C · skill, graph on | 6/6 | 0 | 0/6 | 0/6 | 0 eligible | 1,085.2 s | ≥2,508,403 / ≥39,598 |

Input includes cached tokens. For interrupted runs the last cumulative host sample is a lower bound and may overlap terminal usage. Count the larger observation once for each run. Five failed B reviews consumed 903.9 phase-seconds and at least 2,189,201 input / 34,248 output tokens. Six failed C reviews consumed 1,085.2 phase-seconds and at least 2,508,403 / 39,598. Total phase time includes preparation, capture and gates. Skipped phases have no recorded duration. The CLI supplied no billable dollar cost. Preflight and grading expenses are separate. [Validation and technical preflight](validation.md) · [All 18 trajectories](data/report.md)

## What the comparison supports

- **A and B.** Adding the graph-off review workflow reduced observed joint completions from six to one at these deadlines. B did perform observations, evidence reporting and recheck in all six reviews. B02 produced a terminal turn event but did not return normally within the phase budget. For eligible HTML sessions, A took a median 63.5 seconds (57.5–75.0, six runs). The single B session took 65.5 seconds. Each refactor received its own review, so these are workflow outcomes.
- **B and C.** Adding the graph yielded no additional completed review or accepted patch in this sample. All C sessions actually consulted the graph. Six cold builds took 55–63 milliseconds each, and participants executed 51 successful graph queries. The traces do not identify the portion of the remaining wall time attributable to interpreting the graph, writing evidence, or model and service latency. [Graph usage and uncertainty](graph-usage.md)
- **A and C.** Ordinary sessions completed the downstream task six times. The graph-enabled workflow exhausted the 180-second review budget six times. There is no C refactoring submission on which to judge architecture, correctness or later maintenance effort. Results concern GPT-6.2-Sol medium on this kata and host version. They do not estimate performance across production repositories or different time budgets.

All seven accepted refactors extracted the offer calculation from the cart loop. Six A submissions introduced a calculation module. The B submission used a module-local function in the cart. Five HTML patches called the existing text-printer formatting methods, and two extracted shared formatting functions. The first block includes a completed A patch and both B/C review timeouts. [Every code comparison with patches](code-comparison.md)

## Independent automated grading

Seven fresh Sol medium sessions graded the seven eligible submissions. Each grade passed the checks for source excerpts, review quotations and coverage of the limited two-item oracle. Counts below are claim instances across graded reviews; repeated findings in different runs count separately. Eleven failed reviews have no quality grade.

| Arm | Reviews graded | Oracle matches / available | Missed | Additional source-supported claims | False positives | Pending |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 6 | 7/12 | 5 | 44 | 0 | 9 |
| B | 1 | 1/2 | 1 | 9 | 0 | 4 |
| C | 0 | — | — | — | — | — |

The grader judged the concepts introduced and verification evidence supported in all seven patches. It rated state/dependency handling mixed in all seven. For localization of business rules it rated three A patches supported, three A patches mixed and the one B patch mixed. Explanation received three supported and four mixed judgments, while review-report usability received seven mixed judgments. Recognizable workflow language may reveal a treatment even after explicit labels are removed. Grader time was 870.9 seconds, with 788,309 input and 37,590 output tokens. Monetary cost was unavailable. [Rubric](../../experiments/supermarket-receipt/prompts/grader.md) · [Seven assessments, quotations and source evidence](adjudications.json)

## Data and reproduction

Codex CLI recorded `gpt-6.2-sol` with `medium` in the actual turn contexts. The prepared fixture tree is `1bb98c9dbfd51156e303a6c4a105da78f0096db0`. The model revision is unknown. [Published protocol and digests](frozen-protocol.json) · [Setup, preflight, live, acceptance, grading and aggregation commands](../../experiments/supermarket-receipt/README.md)

The 54 phase slots have individual status records, comprising 32 started phases and 22 skipped phases. The local private series at `.local-evals/receipt-series-01/` retains original traces, stderr, prompts, exact responses, grader materials and rationales, snapshots, Git patches, and check logs. The shareable derivative hashes private records and removes account identifiers and machine-specific paths. A separate code bundle contains all 14 nonempty patches examined for identifying strings. All 14 were applied independently from the prepared fixture, reproduced their expected Git trees and passed the public and independent gates again. [Private artifact index](data/raw-index.json) · [Public checksums](data/SHA256SUMS.json) · [Replay all patches without a model](patches/README.md)
