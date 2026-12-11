# Graph use with a 600-second review window

C participants inspected graph data in **6/6 reviews and 6/6 refactors**. Four reviews and all six refactors ran a runtime query and read its results. The other two reviews inspected nodes and edges directly in the saved report. B recorded **0/6 reviews and 0/6 refactors** with a graph build or query. All twelve B phases ran the workflow with `--graph off`. Their initial and retained reports had status `disabled`, zero nodes and zero edges. The HTML follow-ups used the neutral prompt and received no graph treatment. [Frozen protocol](frozen-protocol.json) · [Participant and organizer procedures](../../experiments/supermarket-receipt/README.md)

## Participant evidence

Each entry identifies one example from the participant's completed shell events in that phase's private `trace.jsonl`. Confirmation required a command that read structural data and output showing the result. For redirected results the subsequent read supplied confirmation. The unit is one phase, even when a participant ran several queries in one command. Setup, CLI help, report generation, and commands quoted in observation records were excluded. The phase file inventories and protocol/trajectory identities were checked against the sealed records. [Raw capture index](data/raw-index.json)

| C block | Review evidence | Refactor evidence |
| --- | --- | --- |
| [01](data/runs/block-01-C.json) | `item_11` queried callers of `handle_offers` and dependencies of the receipt printer. | `item_17` read query results for Teller, offer handling and the TextTest fixture. |
| [02](data/runs/block-02-C.json) | `item_13` inspected a raw edge and filtered node IDs for checkout and printing. | `item_10` queried dependencies of Teller, the cart and the TextTest fixture. |
| [03](data/runs/block-03-C.json) | `item_16` printed Teller dependencies and receipt-printer references with source locations. | `item_13` printed 20 cart edges, 15 Teller edges and zero results for callers of `handle_offers`. |
| [04](data/runs/block-04-C.json) | `item_23` inspected checkout, printer and fixture dependencies. | `item_12` queried the cart, references to offer handling and fixture dependencies. |
| [05](data/runs/block-05-C.json) | `item_25` ran queries in a Python subprocess loop. `item_29` checked the returned bounds and edges. | `item_32` queried callers of the new bundle-pricing helper after the edit. Three calls were marked `possible` at lines 51, 63 and 74 of `shopping_cart.py`. |
| [06](data/runs/block-06-C.json) | `item_17` filtered the saved call edges and printed source locations and resolution labels. | `item_14` queried the fixture and cart. Its display code raised a missing-field error. `item_15` read both result files and printed their edges. |

## What the graph measured

The organizer separately cold-built 12 graphs and ran a dependency query for `ShoppingCart` before each C participant phase. Each setup query returned seven nodes and six edges at its depth bound. Each initial graph had 227 nodes and 332 edges. The extractor parsed all 11 Python inputs. The other 70 files were inventory-only, so the graph reported partial coverage. Of 198 call edges, 47 were possible bindings and 151 were unresolved. C03's empty caller query illustrates why a missing edge cannot settle whether the code is used. Source and behavioral tests remain the evidence for changes to checkout and rendering. [Extractor coverage and interpretation](../../../skills/better-codebase/references/graph.md)

| Organizer timing across 12 C phases | Minimum | Median | Maximum |
| --- | ---: | ---: | ---: |
| Cold graph build, extractor timer | 54.5 ms | 57.4 ms | 92.4 ms |
| Report preparation, including cold build | 213 ms | 233 ms | 341 ms |
| Setup query, whole process | 59 ms | 60.5 ms | 64 ms |
| Setup query, internal traversal | 0.61 ms | 0.63 ms | 0.65 ms |

The two whole-process setup steps together took 3.60 seconds across the 12 C phases. The host supplied no complete participant graph-command timing series for these runs. Time spent interpreting results, checking source and writing the report cannot be isolated from phase duration. The traces establish graph access and show what participants inspected. Its causal contribution to any particular refactor or HTML change remains undetermined. [C phase measurements](data/report.md)
