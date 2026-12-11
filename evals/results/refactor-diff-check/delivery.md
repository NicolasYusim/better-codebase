# What the implementers received

All 36 implementations started from the pinned source code and passed independent acceptance checks. For each exercise, all 18 sessions received byte-for-byte identical copies of the review and the shared part of the task. B and C also received identical instructions to open the implementation reference. Their skill files differed by one paragraph. The host confirmed `gpt-6.2-sol` and `medium` reasoning effort for all 36 sessions. [Frozen inputs](frozen-protocol.json) · [Audit of inputs and delivery](delivery-audit.json)

| Text found in output from successful shell commands | A · ordinary Sol | B · old skill | C · revised skill |
| --- | ---: | ---: | ---: |
| Content from the implementation reference | 0/12 | 12/12 | 12/12 |
| The entire new paragraph on checking the finished diff | 0/12 | 0/12 | 12/12 |

To count a reference as delivered, the audit looked for two substantive lines from the reference or a complete sentence from the new paragraph within a single tool response. To count the entire paragraph, it normalized whitespace and matched the full text. Commands mentioning the filename were counted separately. Each match has a recorded event ID and trace checksum. The matches confirm that the text reached the implementer. Tool output alone does not show how the implementer used it. [Audit script](audit_delivery.py)

Every baseline report and every saved final report for B and C showed graph status `disabled`, zero nodes, and zero edges. A received no graph. The saved host telemetry contained no commands to build or query a graph in any of the 36 implementation sessions.

## What the implementers said in their final responses

After the runs, all 36 final responses were examined against an additional criterion. Each response had to name a specific future change and identify which places it would require editing in both the original and refactored code. **A met the criterion in 0/12 responses, B in 0/12, and C in 0/12.** Lists of changed functions, before-and-after comparisons of test results, and lists of deferred bugs did not qualify by themselves. These counts describe only what the implementers wrote in their final responses. The task did not require them to recount the entire check there.

Two examples illustrate how the criterion was applied. In Supermarket Receipt block 4, C wrote, “A future five-for-amount edit can be reviewed in that branch.” In DiagramPrinter block 1, C wrote, “Queueing, document handling, and backup copying stay together, so a future backup change can be made without editing the admission logic.” Both identify a future change and explain where to make it after the refactor. Neither final response identified the specific places in the original code that would need editing for that same change. The examples and counts played no part in scoring or patch selection. The audit lists the checksum of the original `response.txt` for each of the 36 entries. [Recorded measurements](delivery-audit.json)

To reproduce the audit, run this command in the experiment environment.

```sh
python -B evals/results/refactor-diff-check/audit_delivery.py .local-evals/shared-review-series-01 /tmp/delivery-audit.json
```
