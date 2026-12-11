# DiagramPrinter refactoring with three workflows

**I would keep plain Sol's refactoring (A) in four of six blocks and Better Codebase's graph-assisted refactoring (C) in two.** I preferred A to Better Codebase without the graph (B) in all five blocks where both submitted patches. Both wins for C were close. Its toner checks made the difference in block 2. In block 4 the implementations were similar, and C's tests covered more public behavior. Time and token usage played no part in these choices. [All three refactorings by block](refactor-comparison.md)

For the **HTML print preview**, I would keep A three times, B once and C twice. A separate session wrote each HTML patch from the same instructions. The letter identifies the preceding refactoring. All 17 accepted HTML patches also passed acceptance on the original kata and produced sample output byte-for-byte identical to their output on the refactored code. [HTML comparison](html-comparison.md) · [Results on the original kata](html-on-baseline.json)

## Experiment setup

We used the Python implementation of Emily Bache's exercise from the `with_tests` branch. The exercise asks developers to improve routing and physical printing while preserving behavior. For the follow-up, we asked for an HTML preview that shows the selected print route, source path and destination path without touching the device or changing any files. For a spreadsheet job named `Summary <east>.XLS`, for example, both printing and preview must use `Summary <east>.XLS.xls`. The gallery shows the raw HTML and the rendered result side by side. [Original exercise](https://github.com/emilybache/DiagramPrinter-Refactoring-Kata/tree/3ac55fd8966b290989aa63c938fce0fa4260237d) · [HTML task](../../experiments/diagram-printer/prompts/followup.md) · [Open the gallery](outputs/index.html)

In each of the six blocks, the same model (`gpt-6.2-sol`, medium reasoning effort) started from the same source tree in all three conditions. A used no skill, B used Better Codebase 0.2.1 without the graph, and C used the same skill with the Python graph. We fixed all six A/B/C orderings in advance and allowed 10 minutes each for review and refactoring and 5 minutes for the neutral HTML follow-up. Each condition had one attempt per phase. [Frozen protocol](frozen-protocol.json) · [Conditions and checks](validation.md)

| Condition | Reviews completed | Refactorings accepted | HTML patches accepted | HTML patches accepted on the original kata |
| --- | ---: | ---: | ---: | ---: |
| A · Plain Sol | 6/6 | 6/6 | 6/6 | 6/6 submitted |
| B · Better Codebase without the graph | 5/6 | 5/6 | 5/6 | 5/5 submitted |
| C · Better Codebase with the graph | 6/6 | 6/6 | 6/6 | 6/6 submitted |

B reached the 10-minute review limit in block 3. Its subsequent phases were marked as skipped. The archive contains 54 phase records and 34 nonempty patches. An independent local replay from the original kata verified the Git trees and reproduced the acceptance results for every submitted patch. [Patch manifest](outputs/manifest.json) · [Replay results](replay-summary.json)

## Patches I would keep

| Block | Refactoring | HTML preview |
| --- | --- | --- |
| 1 | **A.** Separates printer readiness from the document lifecycle, removes a local lock that was recreated for every call, and tests the public routes. | **C.** Its test compares the preview path with the argument used for printing. Only C caught a deliberately introduced mismatch in this block. |
| 2 | **C.** One threshold covers all four toners. A test combines an empty toner with an invalid job count and checks which reason the operator sees. | **B.** Preview and print use the same function to select the path. A test checks the selected handler and destination filename and verifies that the output directory is still empty after preview. |
| 3 | **A.** Checks the toner level in one place. Tests show exactly where operations stop if printing, closing the document or writing the backup fails. C was the only alternative. | **A.** Compares the visible fields with the actual print destination and separately tests an absolute filename and default paths. C was the only alternative. |
| 4 | **C.** The three implementations of physical printing are similar. C also tests exporter selection, the exact path, propagation of the exporter's return value and forwarding the object to the physical printer through the public API. | **C.** Its test checks the visible fields and catches even a call to the driver factory that leaves the HTML unchanged. |
| 5 | **A.** Separates device readiness checks from opening, printing and closing the document. Queueing and backup remain visible in the calling method. | **A.** Checks that all three routes pass the right filename to the selected handler and return that handler's exact result. |
| 6 | **A.** Separate scenarios distinguish failure to open a document from failure to print one that is already open. The tests can be read without retracing the implementation's branches. | **A.** Compares the route and path on screen with those used by the print handler for both file availability settings, including the suffixes `.xls`, `.XLS` and `.xlsx`. |

The comparisons identify the closest alternative and a weakness of the selected patch in each block, with links to the exact patches. To assess duplication and whether a rule had a single source of truth, we counted the places that would need editing if the toner threshold or filename extension rule changed. To assess separation of responsibilities, we checked whether the printer readiness criteria could change independently of the device call order. [Refactoring comparison](refactor-comparison.md) · [HTML comparison and test results](html-comparison.md)

## Did refactoring help with the HTML follow-up?

**None of the 17 HTML implementations depended on the preceding refactoring.** The only production file any refactoring changed was `physical_printer.py`. Every HTML patch started with a byte-for-byte copy of the original `diagram_printer.py` and extracted the route and path calculation shared by preview and print during the HTML phase. We applied each HTML patch unchanged to the original kata, reran the upstream, participant and independent tests, and compared the exact output for the same example. All 17 matched. [Per-patch results on the original kata](html-on-baseline.json)

**Two refactorings, 01-A and 04-C, helped verify the later change.** Their tests already called the public `print_diagram` and checked which exporter received which path. This covered the later move of the `.xls` rule into a shared function. Another 14 refactorings added physical printing tests that begin after route selection. Patch 01-B kept the original test suite unchanged. [Routing tests added before HTML](refactor-comparison.md)

In a separate check, we deliberately changed the filename passed to the print handler while keeping the preview text correct. **Seven of the 17 test suites added during the HTML phase detected the error.** The other ten allowed the print path to diverge from the preview, even though their original implementations passed acceptance. This distinction matters to the next developer who changes how the path is calculated. [Test mutations and results by block](html-comparison.md)

## Review findings

Independent grading sessions produced **15 valid assessments** from the 17 completed reviews, five per condition. In all 15, the grader found both mechanisms specified in advance. One concerns selection of the route and destination path, the other the sequence of physical printing operations. All three conditions scored equally on these two points. This result is limited to the reference criteria for one exercise. [Reference criteria](../../cases/refactoring/diagram-printer/oracle.json) · [Assessments, review excerpts and supporting code](adjudications.json)

| Condition | Valid assessments / attempts | Reference matches | Additional supported claims | Claims still pending |
| --- | ---: | ---: | ---: | ---: |
| A | 5/6 | 10/10 | 26 | 8 |
| B | 5/5 | 10/10 | 21 | 9 |
| C | 5/6 | 10/10 | 22 | 10 |

In 03-A, the grader response failed validation of quote uniqueness and accuracy. In 04-C, the grader reached its 300-second limit. Both runs passed refactoring and HTML acceptance. In 03-B the review itself timed out, so the grader never ran. None of the valid assessments classified a claim as a false positive. The counts of additional claims refer to individual statements. Multiple runs could discuss the same code. [Status and usage by phase](data/report.md) · [Machine-readable summary](data/summary.json)

## Did participants use the graph?

The traces confirm that C participants read graph nodes and edges in all 12 review and refactoring sessions. In 11 sessions they ran their own queries and read the results. In the block 3 review the participant inspected edges directly in the JSON report. We confirmed at least 58 participant queries in addition to the organizer's 12 setup queries. In block 4, for example, the participant had to repeat seven queries using graph identifiers after dotted names yielded no results. Query records establish tool use. The reasons for preferring two C patches come from their specific code and tests. [Graph use and resource audit](graph-usage.md) · [Evidence by phase](graph-evidence.json)

## What the results say about Better Codebase

In the earlier Supermarket Receipt task, we preferred a Better Codebase refactoring in three of six blocks. In DiagramPrinter we preferred one in two of six. That makes five selections across twelve blocks in two Python exercises. Each complete block had two skill-assisted variants and one plain Sol variant. The qualitative assessment used visible condition labels, the tasks and model were repeated, and one block lacked a B submission. These results identify specific changes worth keeping. They offer limited evidence of a consistent advantage. [Previous study](../0.2.1-supermarket-receipt-review-600/README.md) · [Selection criteria](../../experiments/diagram-printer/comparison.md)
