# Can a later failure invalidate an earlier selection?

On 12 synthetic Python tasks, the runtime blocked all 12 seeded regressions and retained all 12 correct controls after a selection recheck. These are 24 deterministic executions of Diff Diet. They measure how the runtime handles supplied cases. They do not establish agent performance, coverage of unseen inputs or a general reduction in defect rates.

## Protocol

1. Start with a passing reference program. Capture its current input as a declared case file.
2. Submit either a known bad expression or the reference expression without a comment. The current input passes on both. The runtime accepts the candidate.
3. Submit a later, faulty patch with a new input that exposes the bug. Verify rejection and suspension of the earlier selection.
4. Switch the active input back to its original value. Run `diet recheck` on the selected snapshot at revision 2. Verify that the retained failing input runs again.
5. Expect `unverified` on the seeded regression and `accepted` on the correct control. Stop on any mismatch.

The cases include a cap, two time boundaries, an empty list, Unicode handling, rounding and integer grouping. Each pair is constructed to distinguish the two expressions. The checkout rule here returns zero for nonpositive quantities. The separate [interactive example](../../../examples/diff-diet/results.json) requires an exception.

## Reproduce

Use Git and Python 3.10 or later from the release root.

```sh
python3 -B evals/experiments/retain_case.py fixtures
```

Compare the output with [the recorded statuses](control.txt). See [the inputs and runner](../../experiments/retain_case.py) for the exact examples. The check runner uses disposable local Git repositories and does not contact a model in this mode.

The optional model protocol uses three prompts per task in rotating order. All three see the previous failure. The Diff Diet arm additionally runs the selection protocol. Collection requires a separate budget for 36 model calls. Keep raw logs private, review the expressions before scoring and treat model output as untrusted code. The syntax filter does not isolate execution. No model measurements are included in the deterministic counts.
