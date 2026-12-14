# Experiment archive

[Can a passing test be forgotten?](results/0.3.2-inputs/README.md) Six deterministic protocols exercise baseline replay, passing cases, failures, timeouts, stale inputs and budget limits. Run `python3 -B evals/experiments/verified_inputs.py` from the release root. No model is required.

[Does a later failure block an earlier selection?](results/0.3.1-retention/README.md) Rechecks blocked 12 seeded regressions and accepted 12 correct controls when the active input reverted. This tests the runtime on synthetic cases. It does not measure how often agents catch bugs in real projects.

[Can agents remove unnecessary edits?](results/0.3.0-reductions/README.md) All 18 proposals passed held-out examples on six small Python and TypeScript tasks. The median change was two lines in every group. Diff Diet added verification time. These tasks did not establish a size advantage.

[Quick Review comparison](results/0.2.3-quick-review/README.md) · [Earlier review costs](results/0.2.2-review-cost.md) · [Adding a six-item offer](results/0.2.2-six-for-amount/README.md) · [Blind refactoring comparison](#refactoring-experiment)

The evaluation scenarios include the four original quick cases with expected findings and examples of refactors to reject. Alongside [payment retries](cases/overengineering/payment-retries/README.md) and [discount policies](cases/duplication/discount-policies/README.md), two cases cover different review failures.

- [Tenant context](cases/architecture/tenant-context/README.md) asks whether an order keeps the right tenant identity across an asynchronous boundary.
- [Session expiry](cases/testing/session-expiry/README.md) asks how a test can pass when a duration in seconds is added to a timestamp in milliseconds. The test checks the call to save the session and misses the expiry value it saves.

To compare the skill with an ordinary review, give each fresh session only the case’s `repo/` directory. Use the same model version and prompt, with the same tools, permissions and runtime budget. Keep the answer key in `oracle.json` out of both sessions until scoring. The rubric counts false positives as well as correct findings, including suggestions presented as optional cleanup.

Run `python3 evals/harness.py fixtures` for the four quick fixture baselines. The harness records raw host responses or startup failures and supports independent scoring. The repository also includes targeted regression cases. [Evaluation protocol](README.md) · [Verified tools and platforms](results/0.2.0-compatibility.md)

### Can a passing retry erase a failure?

One command tested −1, then −2 against the same patch. The first input passed. The second exposed a missing guard. Diff Diet 0.2.9 retains both outcomes and refuses to confirm the earlier success. [Replay the experiment](results/0.2.9-diet-history/README.md).

### What exactly did you approve?

Two sessions ended at the same code, but one checkout had a new six-item offer. Reusing the first approval in the second session silently changed the total from 10 to 12 in 0.2.7. Version 0.2.8 refused the stale approval. Across 11 shared scenarios on this checkout, 0.2.7 lost expected behavior in five. Version 0.2.8 preserved it in all 11. [Reproduce the targeted cases across six releases](results/0.2.8-diet-history/README.md).

### Quick Review on six small repositories

In [24 fresh chat reviews](results/0.2.3-quick-review/README.md), median time went from 75.1 seconds with 0.2.2 to 47.7 seconds with 0.2.3. Ordinary Sol took 35.3 seconds. Each condition found all four seeded defects and left both clean cases alone under manual scoring. Each fixture had one run per condition. Larger projects and full reviews remain open questions.

### Refactoring experiment

Better Codebase 0.2.1 asks one extra question before handing back a refactor. If a maintainer had to change the same rule tomorrow, what would they edit in the old code and in the new? In one Supermarket Receipt patch, the revised skill put the eligibility check, price of leftover items and receipt label for a five-item offer in the same branch. Previously, understanding that offer required following two separate checks for its type. [Compare the previous patch](results/refactor-diff-check/data/patches/receipt/block-03-B.patch) · [See the revised patch](results/refactor-diff-check/data/patches/receipt/block-03-C.patch)

We ran six blocks on each of two Python exercises, Supermarket Receipt and DiagramPrinter. In each block, ordinary Sol, Sol with the previous skill and Sol with the revised skill worked from the same code and written review, in fresh sessions with ten minutes each. The graph was off. All 36 refactors passed independent behavior checks. A model judge ranked each block’s anonymous patches, including their tests. The revised skill placed above ordinary Sol in **7 of 11 scored pairs** and above the previous skill in **6 of 11**. One of the 12 planned primary ballots was unavailable. Ordinary Sol and the revised skill each placed first in four blocks. [Full results and patches](results/refactor-diff-check/README.md) · [Design and judging criteria](experiments/refactor-diff-check/design.md)

Three blinded model reviewers later compared just the production code from the two skill versions. Across 12 pairs they preferred the revised code in **5**, the previous code in **2**, and called **5** ties. The five-item offer above was a unanimous choice. These were repeated runs on two exercises. A follow-up measured the next change to the discount rules. [Votes and code examples](results/refactor-diff-check/production-review.md)

### Adding a new discount after refactoring

We asked fresh sessions to add a six-item offer while keeping the existing five-item one. **All 24 first attempts passed**, including six on the original code. Each patch touched the same three files. Starting from refactors by the revised skill, the median time was 54.5 seconds, compared with 62.6 seconds on the original. The earlier skill had a median of 52.3 seconds. Six blocks on one exercise leave the value of the initial refactor uncertain. [Per-run timings, patches and checks](results/0.2.2-six-for-amount/README.md)

### 0.2.1 verification and Supermarket Receipt

Diff impact now exposes query limits in rendered reports and exports. Diff Diet preflights changes to ignore visibility and stops its timed-out checks and their descendants. The Python analyzer distinguishes explicit package bindings from qualified module paths. Eval grades verify every captured file, and live Codex reviews require a completed turn and matching final answer.

The Supermarket Receipt study compares ordinary review, Better Codebase with graph off, and the same workflow with a local graph. It follows each review into refactoring and gates a fresh HTML receipt task on independent behavior checks. At the frozen 180-second review deadline, all six ordinary trajectories, one of six graph-off trajectories and zero of six graph-enabled trajectories passed both the refactor and HTML gates. All seven admitted HTML follow-ups passed. The common starting point includes a verified fix for incomplete groups of two. [Study protocol and commands](experiments/supermarket-receipt/README.md) · [Results and limitations](results/0.2.1-supermarket-receipt/README.md)

A separately frozen series gave all three conditions 600 seconds for review. All 18 refactors and all 18 HTML follow-ups passed. In a post-study comparison of the code and tests, Codex preferred ordinary Sol in three refactoring blocks, Better Codebase with the graph off in two, and Better Codebase with the graph on in one close decision. Both graph-off selections put the rule for pricing leftover units in one place for all three bundle offers. Across six repetitions on this kata, no workflow showed a consistent maintainability advantage. [Six block decisions and exact patches](results/0.2.1-supermarket-receipt-review-600/README.md#patch-selections-by-block)

Each HTML follow-up ran in a fresh session with the same prompt. All 18 HTML patches also applied directly to the original prepared kata, passed acceptance and reproduced their sample receipts byte for byte. The original `Receipt` interface already supplied everything the HTML task needed. [Ten-minute study](results/0.2.1-supermarket-receipt-review-600/README.md) · [Gallery of 18 receipts](results/0.2.1-supermarket-receipt-review-600/outputs/index.html)

### DiagramPrinter on Better Codebase 0.2.1

The same ten-minute review protocol ran on Emily Bache’s Python DiagramPrinter kata. Seventeen of 18 trajectories passed both implementation stages. In six within-block comparisons, ordinary Sol supplied the preferred refactor four times and Better Codebase with the graph enabled twice. One graph-off review timed out. Every accepted refactor changed physical printing, and every HTML print-preview patch passed when applied directly to the original kata. Two refactors added public routing tests that remained useful during the HTML change. [Results and exact patches](results/0.2.1-diagram-printer/README.md) · [Preview gallery](results/0.2.1-diagram-printer/outputs/index.html)
