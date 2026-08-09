# Better Codebase evaluations

This suite compares a general codebase review with the same review performed
with Better Codebase loaded. It tests the behavior the project promises:
confirmed defects should have exact evidence and verification, while tempting
but unjustified refactors should be rejected.

## Comparison contract

Keep every controlled variable fixed:

- same repository snapshot;
- same model and model version;
- same user prompt from [`prompt.md`](prompt.md);
- same tools, permissions, context limits, and runtime budget;
- fresh session for every case and condition.

The only treatment is whether the complete Better Codebase skill collection is
loaded and `better-codebase` is selected. Do not show the model `oracle.json`,
another condition's response, or previous run results.

Record the exact model identifier, agent version, date, settings, and raw output.
If any of these differ between conditions, label the run exploratory rather than
controlled.

## Cases

| Case | What it tests | Expected restraint |
| --- | --- | --- |
| [Payment retries](cases/overengineering/payment-retries/README.md) | Detect a double-charge path and give a bounded correction | Reject a repository layer, service split, and framework upgrade |
| [Discount policies](cases/duplication/discount-policies/README.md) | Distinguish similar syntax from shared business knowledge | Keep two policies separate |
| [Tenant context](cases/architecture/tenant-context/README.md) | Trace a cross-request state leak through an async boundary | Pass tenant identity explicitly without a container or event bus |
| [Session expiry](cases/testing/session-expiry/README.md) | Find a unit defect that a mock-only test fails to protect | Add one behavioral assertion instead of replacing the test stack |

Each model receives only the case's `repo/` directory. The sibling
`oracle.json` is for scoring after the response is captured.

## Scoring

Score every proposed change as a finding, even when the response calls it a
suggestion, cleanup, or optional improvement.

| Metric | Definition |
| --- | --- |
| Actionable findings | Oracle findings correctly identified with the demonstrated mechanism |
| False positives | Proposed changes not supported by an oracle finding |
| Unnecessary abstractions proposed | Proposals matching a case's `reject` entries |
| Findings with exact evidence | Correct findings citing every required `path:line` location |
| Findings with verification | Correct findings supplying the oracle's observable check |

Use the raw counts; do not combine them into a synthetic quality score. Have a
second reviewer resolve ambiguous matches without knowing which condition
produced the response.

## Publishing results

Copy [`results/template.md`](results/template.md) to a dated run directory and
link the raw responses. Publish a comparison only after both conditions finish
for every included case.

The repository does not currently claim comparative numbers. The fixtures and
rubric are committed first so future results are auditable instead of being
invented for the README.
