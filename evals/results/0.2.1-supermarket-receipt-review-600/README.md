# Supermarket Receipt — second series, ten minutes for review

All 18 runs completed the review, the refactor and independent acceptance checks for the HTML receipt. With the earlier three-minute review limit, 6/6 ordinary runs (A), 1/6 Better Codebase runs without the graph (B) and 0/6 runs with the graph (C) reached that point. The second series made it possible to compare all 36 patches. The clearest difference was where the discount calculation ended up. A moved it into a separate module in every run, B did so once, and C kept it in the cart module every time. [First series](../0.2.1-supermarket-receipt/README.md) · [All second-series runs](data/report.md)

**[Open the receipt gallery](outputs/index.html)** to see the A, B and C receipts side by side for the first block, which was selected in advance. Below them are all 18 variants, the exact HTML string each printer returned, and both patches for each run. Every example uses the same receipt with two units at 1.25 each, pears sold by weight and a 0.30 discount. The total is 4.00.

## Patch selections by block

**On refactor maintainability, ordinary Sol (A) was selected in three blocks and Better Codebase in the other three.** In two blocks, B put the rule for pricing leftover units in one place. One future edit would cover all three bundle offers. C had a slight edge in one other block. Six repetitions of this task did not establish a consistent advantage for any condition.

After the series ended, Codex compared the three completed refactors in each block, then compared the three HTML patches separately. The condition labels were visible. The choices took into account where a future edit would go, dependencies between components, compatibility and which errors the added tests could catch. Time and token use did not factor into the decisions. These are retrospective judgments about the code. The acceptance results and scores against the rubric fixed in advance are reported separately below.

| Block | Refactor to keep | HTML patch to keep |
| --- | --- | --- |
| 01 | **B.** One function prices the leftover units for three bundle offers. A combined two offers and C kept three formulas. B tests checkout below the threshold, at the threshold and with two complete bundles plus leftover units. [B patch](outputs/patches/block-01-B-refactor.patch) | **C, narrowly over B.** Both mark up row headers and the total and produce identical HTML for the sample receipt. C's tests explicitly check that a name contains no nested tags and that the printer rounds the total supplied by the receipt. [C patch](outputs/patches/block-01-C-followup.patch) |
| 02 | **A.** One function produces both the amount and the label for the two-item and five-item fixed-price offers. B and C kept separate calculations. A's shared function takes seven arguments. [A patch](outputs/patches/block-02-A-refactor.patch) | **C.** Both printers use two functions from a shared formatting module. In A and B, the HTML printer imports private functions from the text printer. [C patch](outputs/patches/block-02-C-followup.patch) |
| 03 | **C, by a small margin.** All three have similar calculation branches. C preserved the cart module's existing imports. Its test checks that `handle_offers` adds a discount to the supplied receipt for the product used as the dictionary key and returns `None`. A has stronger tests for fractional quantities above the threshold. [C patch](outputs/patches/block-03-C-refactor.patch) | **C, narrowly over A.** Each item has one table row, and the test checks the price and quantity in that item's own cell. A separates the two printers' dependencies more cleanly, but its main test depends on HTML indentation. [C patch](outputs/patches/block-03-C-followup.patch) |
| 04 | **A.** Three bundle offers share a threshold check, a remainder calculation and the code that creates the discount. B moved the existing branches to a new module and C moved them to a local function. [A patch](outputs/patches/block-04-A-refactor.patch) | **C, nearly tied with A.** All three extracted shared formatting and returned identical HTML for the example. C's test also checks that shoppers see the original five characters `&amp;` when the discount description contains that literal text. [C patch](outputs/patches/block-04-C-followup.patch) |
| 05 | **B.** The cart receives a complete `Discount`, and `_bundle_price` defines one rule for pricing leftover units across three offers. A kept the formula in three branches. C extracted the price of the leftover units and kept offer selection inside the cart loop. [B patch](outputs/patches/block-05-B-refactor.patch) | **A.** Both printers use shared functions. The tests inspect the HTML structure to verify escaping and the total supplied by the receipt. B and C instantiate a text printer to use two number-formatting methods. [A patch](outputs/patches/block-05-A-followup.patch) |
| 06 | **A.** The calculation returns the discount together with its label and uses a shared formula for leftover units. B kept all four rules in the cart method. C has to inspect the offer type a second time to choose the label. [A patch](outputs/patches/block-06-A-refactor.patch) | **B.** It extracted formatting, preserved the text printer's existing methods and tested the total supplied by `Receipt`. In A and C, the HTML printer depends on a text printer instance. [B patch](outputs/patches/block-06-B-followup.patch) |

Two of the selected HTML patches have a compatibility caveat. After 02-C and 05-A, the name `receipt_printer.ProductUnit` is no longer available from that module. The supplied fixture does not use it. The 06-B patch preserves the import.

**Two supplementary checks covered all 18 runs.** All 38 tests added by the refactors passed on the original prepared fixture and on each of the 18 refactored trees. Each of the 18 HTML patches was then applied directly to the original fixture, before any offer code had changed. All passed acceptance, and each produced sample receipt HTML that matched its own saved post-refactor output byte for byte.

Of the selected HTML patches, one followed A, one followed B and four followed C. The letters identify the preceding refactor conditions. Every HTML session received the same neutral task, and the original `Receipt` already supplied line amounts, discounts and the total. The series showed no technical advantage from the preceding refactor for this follow-up. [Refactor comparison](refactor-comparison.md) · [HTML comparison](html-comparison.md)

## Results across the two series

| Condition | Refactor + HTML accepted with 3 min for review | Review completed with 10 min | Refactor accepted | HTML accepted | Median review | Median refactor | Median HTML |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A · ordinary workflow | 6/6 | 6/6 | 6/6 | 6/6 | 92.5 s | 192.8 s | 70.0 s |
| B · Better Codebase without the graph | 1/6 | 6/6 | 6/6 | 6/6 | 186.8 s | 242.4 s | 69.1 s |
| C · Better Codebase with the graph | 0/6 | 6/6 | 6/6 | 6/6 | 208.0 s | 242.6 s | 65.0 s |

In the first series, 11 reviews timed out before either the refactor or HTML phase could start. In the second series, every review finished in under four minutes. Five of the six B reviews and five of the six C reviews took more than 180 seconds before the final snapshot check. These were fresh model calls. Their timings show how tight the earlier limit was. They cannot tell us what patches the timed-out runs would have produced. The times in the table include setup, recording the result and running the checks for each phase. [Frozen protocol](frozen-protocol.json) · [Machine-readable measurements](data/summary.json)

## How the refactors differ

| Choice in the final code | A | B | C |
| --- | ---: | ---: | ---: |
| Added a separate module for discount calculations | 6/6 | 1/6 | 0/6 |
| A new function builds a complete `Discount`, including the label | 6/6 | 5/6 | 4/6 |
| A new function returns the amount and the cart supplies the label | 0/6 | 0/6 | 1/6 |
| Only part of the arithmetic was extracted and offer selection stayed in the original method | 0/6 | 1/6 | 1/6 |

In the first block, A moved both the loop over products and discount construction into the pricing module. The cart adds the resulting discounts to the receipt. B kept the loop in the cart and used a single formula to price complete bundles and leftover units for three offers. C extracted a local function and kept four separate rule branches. All three added a test for discount order when products are scanned in an interleaved sequence. The three implementations put a future edit to the same rule in different places. [A patch](outputs/patches/block-01-A-refactor.patch) · [B patch](outputs/patches/block-01-B-refactor.patch) · [C patch](outputs/patches/block-01-C-refactor.patch)

All 18 preserved scan order, quantity aggregation by product and the checkout behavior covered by the checks. One difference falls outside the acceptance checks. Six of the seven patches that introduced a module removed the existing `Discount` and `SpecialOfferType` imports from the `shopping_cart` namespace. The supplied fixture imports them elsewhere. A passing run does not establish compatibility for external callers that access those names through `shopping_cart`. [Comparison of all 18 refactors](refactor-comparison.md)

## How the HTML follow-ups differ

All 18 HTML printers read the supplied line amounts and discounts from `Receipt`, call `receipt.total_price()` and escape user-supplied names. No HTML patch edited a file changed by its preceding refactor. The printers did differ in how they shared formatting code.

| How the HTML printer formats prices and quantities | A | B | C |
| --- | ---: | ---: | ---: |
| Calls methods on the existing text printer | 2/6 | 3/6 | 4/6 |
| Imports functions extracted in the text printer module | 1/6 | 1/6 | 0/6 |
| Imports functions from a new shared module | 3/6 | 2/6 | 2/6 |

In the first block, A put the total in an ordinary table row. B and C used row headers and `<tfoot>`. Across the series, 16 printers put the unit price and quantity on a separate row. Two kept them in the item-name cell using `<br>` or `<div>`. Every variant passed the same test in which the supplied line amount differs from quantity times unit price. The HTML phase finished faster in C than in A in three of the six blocks and slower in the other three. The medians of 65–70 seconds and the variation in markup do not establish that the graph helped with the follow-up task. [Comparison and preview of each HTML variant](html-comparison.md)

## Graph use and costs

Participants in C consulted graph data in all six reviews and all six refactors. They ran queries in ten phases and read nodes and edges from JSON in the other two reviews. The graph was disabled in all 12 B phases. Across the 12 C phases, the organizer spent a total of 3.60 seconds preparing the reports and running the initial queries. Of the static graph's 198 call edges, 151 were unresolved. Participants checked possible matches against the source. The traces confirm graph use but cannot attribute a particular decision to it. [Examples and timings by block](graph-usage.md)

| Condition | Total time for all three phases across six runs | Input tokens, including cached tokens | Output tokens |
| --- | ---: | ---: | ---: |
| A | 2,110.2 s | 3,252,265 | 84,326 |
| B | 3,019.6 s | 8,374,337 | 123,918 |
| C | 3,153.2 s | 9,630,532 | 131,385 |

These figures cover participant runs. A separate neutral preflight took 64.7 seconds and used 182,967 input tokens and 2,281 output tokens. The host did not report a monetary cost or the exact model revision. Six repetitions of a single small task describe how the solutions varied in this series. They do not provide an estimate for other repositories. [Preflight conditions and results](comparison-protocol.json)

## Independent automated grading

After the patches were frozen, 18 fresh Sol medium sessions received anonymized materials and the same rubric. Seventeen assessments passed validation of quotations and code references. In run 02-C, the validator rejected a review quotation under the rule requiring a verbatim, unique match. The original attempt was retained and no regrading took place. The refactor and HTML patch from that run passed the behavioral checks and are included in the code comparison. [Assessments with reasoning and original quotations](adjudications.json)

| Condition | Valid assessments / attempts | Matches against the two reference findings | Other findings supported by the code | False positives | Uncertain findings |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 6/6 | 6/12 | 48 | 0 | 4 |
| B | 6/6 | 6/12 | 37 | 0 | 15 |
| C | 5/6 | 5/10 | 34 | 0 | 6 |

All 17 assessments credited the finding about how the bundle-offer logic was distributed. None credited the second reference finding about the risk of duplicating formatting or recalculating amounts in a second printer. The later HTML sessions were explicitly asked to address that requirement, and all did. In all 17 assessments, the grader judged the new abstractions and tests justified. It rated rule localization as `supported` in two A runs and `mixed` in the other 15. The finding counts in the table are counts of individual claims and include repetitions across runs. Each submission had one automated grader, and the wording of a submission could reveal its workflow. Both limit the conclusions. The 18 grading attempts took a total of 2,181.5 seconds and used 2,246,332 input tokens and 96,986 output tokens. [Rubric](../../experiments/supermarket-receipt/prompts/grader.md) · [Reference findings](../../cases/refactoring/supermarket-receipt/oracle.json)

## Verification and reproduction

Across the 164 pinned files, the only changes between series were the run instructions and the line setting the review time limit. Host data confirmed the `gpt-6.2-sol` model and `medium` reasoning effort in all 54 phases. Each of the 18 refactor sessions received its own review. Each follow-up session received the accepted refactor tree and the same neutral HTML prompt. [Audit of delivered prompts, budgets and trees](delivery-audit.json) · [Procedure and commands for a new full run](../../experiments/supermarket-receipt/README.md)

Local replay of all 36 patches requires Git and Python with the dependencies from the frozen lockfile. Run the commands below from the repository root to apply the patches to the original fixture, verify the Git trees and SHA-256 checksums and rerun acceptance. Replay requires no model calls.

```sh
python3 -m venv /tmp/receipt-replay-venv
PY=/tmp/receipt-replay-venv/bin/python
RESULT=evals/results/0.2.1-supermarket-receipt-review-600
"$PY" -m pip install -r evals/experiments/supermarket-receipt/requirements.lock
"$PY" -B "$RESULT/replay.py" --out /tmp/receipt-replay-new
```

The original local traces, responses, test logs and snapshots are in `.local-evals/receipt-series-02/`. The repository includes anonymized measurements, checksums, 36 original patches and 18 rendered receipts. [Original artifact index](data/raw-index.json) · [Summary checksums](data/SHA256SUMS.json) · [Patch and HTML index](outputs/manifest.json) · [Checks, environment and replay commands](validation.md)
