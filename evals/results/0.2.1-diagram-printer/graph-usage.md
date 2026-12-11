# DiagramPrinter graph use and resource costs

**Participants in condition C saw graph data in all six reviews and all six refactorings.** In five reviews and six refactorings they ran graph queries themselves and read the results. In the block 03 review the participant filtered edges directly in the saved report. We confirmed **at least 58 participant queries** in total. The organizer separately ran 12 setup queries. [Trace event numbers and checksums](graph-evidence.json)

In condition B, the graph was disabled in all 11 skill-assisted phases that started. The initial and saved reports show status `disabled`, zero nodes and zero edges. We found no graph use in the B traces we inspected. After the review timed out in block 03, B's refactoring and HTML follow-up were skipped. Condition A and the neutral HTML sessions received no graph from the organizer. [Experimental conditions](../../experiments/diagram-printer/README.md)

## What participants in C read

The counts below are confirmed `bc.py query` invocations. A repeated query with a different name or identifier counts separately. Event numbers refer to the trace for the corresponding phase. [Full evidence](graph-evidence.json)

| Block | Review | Refactoring |
| --- | --- | --- |
| 01 | **3.** Searched for `do_print`, then checked dependencies of routing and physical printing in events 13 and 22. | **3.** In event 11 one name returned no match, while the result for `do_print` showed driver calls. In event 12 the participant read the routing module's dependencies. |
| 02 | **6.** In event 17 the participant compared the public and internal print methods and inspected the physical route, references to `PrintMetadata` and test dependencies. | **4.** In events 14–15 the participant looked for dependencies of two modules and callers of `do_print`. A more specific identifier returned the method node with zero incoming edges. |
| 03 | **0.** In event 12 the participant read line numbers and call bindings directly from the report, including an unresolved call to `self._print_diagram`. | **2.** In event 18 the participant saw that both dependency queries returned limited results. In event 20 they read edges from the original graph alongside the source lines. |
| 04 | **4.** In events 16 and 20 the participant compared dispatcher and physical printing dependencies and checked twice for callers of `do_print`. | **14.** In event 12 all seven dotted names returned zero starting nodes. In event 17 the participant queried seven identifiers from the report and retrieved dependencies. Between these attempts, a loop in event 16 received an empty list and ran no queries. |
| 05 | **4.** In events 12 and 16 the participant checked incoming calls and dependencies. A more specific identifier for the internal dispatcher returned nine edges. | **3.** Events 20–22 saved the results, and the participant read them in event 24. For physical printing the results showed 19 dependency edges and zero incoming edges. |
| 06 | **12.** Two sets of six queries in events 13 and 17. In the second set the participant used the graph's identifier for the internal dispatcher and displayed bindings with line numbers. | **3.** In event 12 the participant queried dependencies of two modules and incoming calls. In event 14 they read all three results before a separate check of installed packages failed. |
| **Total** | **29** | **29** |

Block 02 illustrates a limitation. A query for the exact node `DiagramPhysicalPrinter.do_print` found zero incoming edges. The dispatcher calls `diagram_physical_printer.do_print(...)` and the test calls `printer.do_print(...)`. The extractor recorded both calls with unresolved bindings. The empty result therefore gives no grounds for removing the method. The trace establishes that the participant saw the result. It cannot establish how the query affected patch quality. [Dispatcher call](https://github.com/emilybache/DiagramPrinter-Refactoring-Kata/blob/3ac55fd8966b290989aa63c938fce0fa4260237d/python/diagram_printer.py#L51) · [Test call](https://github.com/emilybache/DiagramPrinter-Refactoring-Kata/blob/3ac55fd8966b290989aa63c938fce0fa4260237d/python/tests/test_diagram_printer.py#L55) · [Extractor limitations](../../../skills/better-codebase/references/graph.md)

## Graph prepared by the organizer

The organizer rebuilt the graph before each of the 12 C phases. Each graph contained 278 nodes and 361 edges. The extractor processed 11 Python files and listed another seven files only in the project inventory. There were no parse errors. Of the 181 call edges, 32 had a possible binding and 149 remained unresolved. In all 12 runs the initial dependency query for `DiagramPrinter` returned 10 nodes and 9 edges and reached its configured depth limit. [Protocol](frozen-protocol.json)

| Organizer timing across 12 C phases | Minimum | Median | Maximum |
| --- | ---: | ---: | ---: |
| Graph build, extractor timer | 43.9 ms | 46.8 ms | 55.1 ms |
| Full report preparation, including graph build | 189 ms | 207.5 ms | 291 ms |
| Initial query, whole process | 60 ms | 62 ms | 71 ms |
| Initial query, graph traversal only | 0.68 ms | 0.69 ms | 0.80 ms |

Report preparation and setup queries took **3.368 seconds** in total. The host did not report durations for individual participant commands, so we could not isolate graph-reading time within a phase. [Calculation script](graph_audit.py)

## Participant resource use

The table includes every participant session that started, including neutral HTML follow-ups and B's interrupted review. Times are summed across sessions. Cached tokens are included in total input tokens. The host reported no dollar cost for any session. [Usage calculation](../../experiments/supermarket-receipt/reporting.py)

| Condition | Sessions started | Model process time, s | Whole phase, s | Input tokens | Of which cached | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 18 | 1,971.169 | 1,985.906 | 3,008,752 | 2,641,536 | 67,396 |
| B | 16 | 3,233.866 | 3,249.548 | ≥6,257,682 | 5,111,680 in 15 completed sessions | ≥105,170 |
| C | 18 | 3,652.643 | 3,671.333 | 8,612,701 | 8,018,560 | 129,328 |

B's 15 completed sessions totaled 5,630,666 input tokens and 97,147 output tokens. The last reading from the interrupted review added 627,016 input tokens and 8,023 output tokens. The complete total for B is unknown. These figures describe the resources used to run the experiment. The patch comparisons assess code quality separately. [Refactorings](refactor-comparison.md) · [HTML follow-ups](html-comparison.md)

## How to reproduce the measurements

Run `python3 -B graph_audit.py PRIVATE_SERIES` from this directory on a sealed capture. The script uses the experiment reporter to verify the protocol, phase records, source snapshots and patch lineage. It reads the organizer's saved graphs and produces one row for each of the 24 scheduled B/C review and refactor phases. The neutral HTML follow-up has its own participant session and receives no organizer graph. [Audit script](graph_audit.py) · [Frozen protocol](frozen-protocol.json)

For each phase with a trace, inspect the participant's completed shell events and their output. A confirmed query requires both execution and visible graph results. Include redirected results when a later event reads them. Count calls within loops only when the executed path and returned output substantiate the count. A direct read requires visible structural data from the saved graph, such as nodes, edges or bindings. A query returning an explicit empty result also counts. A command mentioning the query API, CLI help, a report status or a command quoted in an observation supplies insufficient evidence on its own. These rules match the previous comparison. [Supermarket Receipt graph audit](../0.2.1-supermarket-receipt-review-600/graph-usage.md)

To reproduce the participant totals, pass `--evidence graph-evidence.json`. Its top-level keys are `protocol_sha256` and `phases`. A phase entry contains the private trace's SHA-256, `queries` triples (executing event number, result event number, minimum confirmed invocations), and `reads` (direct-read event numbers). The script checks that every referenced event exists and each result has output. The human inspection establishes what that output contains. An omitted entry is unassessed. Empty lists record an inspected trace with no confirmed graph use. The public evidence format contains no raw commands, local filesystem paths or participant output.

## Measurement units

- **Participant access** counts distinct phases with confirmed query results or direct reads. A phase that does both contributes once. The invocation count answers a different question and can exceed the number of phases.
- **Organizer setup** includes the initial graph build, saved graph size and bounded setup query before the participant starts. Preparation time includes the cold build. Whole-process query time includes traversal. Sum only the two whole-process durations when calculating setup overhead.
- **Expenses** cover started participant sessions for review, refactoring and the neutral HTML follow-up. Each metric carries its count of reporting sessions. A complete total requires data for every started session. For incomplete token reporting the reporter sums the largest available observation per session across terminal and overlapping cumulative counts. Cached input is a subset of input. Setup is timed separately. [Expense calculation](../../experiments/supermarket-receipt/reporting.py)
