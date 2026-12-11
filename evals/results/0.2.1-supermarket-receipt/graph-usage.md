# Graph use during the Supermarket Receipt study

All six C participants queried the graph and inspected graph fields in the saved report. They issued **51 successful runtime queries** across 14 completed shell commands. Five participants saved observations and rendered a new report. All six reviews timed out before a successful terminal turn, so C supplied no refactoring or follow-up outcome. [Study protocol](../../experiments/supermarket-receipt/README.md)

## Provision, use and time

Each C review started with one cold build and one organizer-run dependency query for `ShoppingCart`. Each setup query returned seven nodes and six edges and reported its depth limit. The participant counts below come from their subsequent command traces. Elapsed times are milliseconds, rounded to the nearest millisecond.

| C review | Participant queries | Explicit graph reads | Query trace items | Cold build | Setup query, process | Participant rebuild |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| [01](data/runs/block-01-C.json) | 14 | 3 | 10, 12, 14, 22 | 60 | 62 | 71 |
| [02](data/runs/block-02-C.json) | 7 | 4 | 26, 30 | 55 | 61 | 60 |
| [03](data/runs/block-03-C.json) | 11 | 5 | 13, 16 | 59 | 94 | 59 |
| [04](data/runs/block-04-C.json) | 4 | 4 | 13, 22 | 58 | 61 | 60 |
| [05](data/runs/block-05-C.json) | 11 | 3 | 18, 23 | 63 | 62 | 60 |
| [06](data/runs/block-06-C.json) | 4 | 4 | 15, 25 | 56 | 60 | No rebuild recorded |

For the query count, inspect the numbered `item_N` events in each private `review/trace.jsonl`. Expand executed loops and subprocess calls and check their outputs. An empty query result still counts as an execution. The count excludes CLI help, commands written into observations, general report reads and the organizer's setup query. An explicit read is one successful participant shell command that prints or filters the report's graph metadata, nodes or edges. The 23 reads can overlap query batches. C05 also printed graph metadata in a command whose final exit code was 1, excluded from the read count. The raw index identifies the retained captures by digest. [Raw capture index](data/raw-index.json)

The build columns use the extractor's own timers from `initial-graph.json` and the participant's rerendered `evidence/report.json`. The setup query column includes CLI startup and report loading. Its internal traversal took 0.63–2.26 ms. Ten participant query results printed an internal traversal time of 0.62–0.68 ms. The captures lack participant command wall times for the full set of 51. These measurements leave the participant's time reading and interpreting results unknown.

## What participants saw

Each cold graph indexed 11 of 11 Python files, with 70 additional inventory-only files and zero parse failures. It contained 227 nodes and 332 edges. Of 198 call edges, the extractor marked 47 possible and 151 unresolved. For example, C02 received empty caller results for three qualified names. A later query for `the_cart.handle_offers` returned an unresolved call at `teller.py:24`. C01 inspected that site and the indexed dependencies of checkout, discount calculation and receipt rendering. [C02 evidence](data/runs/block-02-C.json) · [C01 evidence](data/runs/block-01-C.json)

All six C traces also contain source inspection and runs of the 18 public tests. The five saved reports anchor findings in source, including `shopping_cart.py`, `teller.py` and the existing tests. The graph supplied candidates to investigate. Those records do not establish whether the graph caused a finding or improved a patch. [C03 evidence](data/runs/block-03-C.json) · [C05 evidence](data/runs/block-05-C.json)

## Graph-off workflow and deadlines

All six B reviews retained graph-off reports with participant observations, source-bound findings and successful evidence rechecks. Their traces contain no participant runtime graph query or build. B03 completed review, passed refactoring acceptance and passed the neutral follow-up. B02 emitted `turn.completed`, then exceeded the deadline before the CLI returned normally. The remaining four B timeouts had no terminal completion in their traces. [B03 result](data/runs/block-03-B.json) · [B02 result](data/runs/block-02-B.json)

All six C reviews reached at least one successful recheck. C01–C05 also rendered their observations before timeout. C06 retained the initial report with zero findings and no participant observation file. The budgets included setup, tools, model work and CLI completion. The recorded graph builds and setup queries account for a fraction of a second per review. The traces do not apportion the remaining time among model reasoning, service latency and work on the evidence report. [C06 result](data/runs/block-06-C.json) · [Raw capture index](data/raw-index.json)
