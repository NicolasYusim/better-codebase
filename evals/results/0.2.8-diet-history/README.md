# What exactly did you approve?

Two sessions can end at the same code. In one, the selected patch just removes a helper. In the other, it also drops a new six-item offer from the working tree. Version 0.2.7 accepted the first approval in the second session. The price of six items went from 10 to 12. Version 0.2.8 refused that approval and preserved the price of 10.

## Results

Across **11 scenarios supported by both releases**, 0.2.7 changed an expected result in five cases. Version 0.2.8 preserved the tested behavior in all 11. A twelfth case exercises late confirmation, introduced in 0.2.8.

| Scenario | 0.2.3 | 0.2.4 | 0.2.5 | 0.2.6 | 0.2.7 | 0.2.8 |
| --- | --- | --- | --- | --- | --- | --- |
| Retry the identical tree after declaring a gap | Kept | Kept | Kept | Kept | Kept | Kept |
| Add a comment and omit the gap | Changed | Changed | Changed | Changed | Changed | Kept |
| Change spacing and omit the gap | Changed | Changed | Changed | Changed | Changed | Kept |
| Reject before checks, then retry with a comment | Changed | Changed | Changed | Changed | Changed | Kept |
| Flag a selection after both budgets run out | — | — | — | Blocked | Blocked | Blocked |
| Reuse a review for a different gap | — | — | — | — | Changed | Blocked |
| Reuse approval after a different capture | — | — | — | — | Changed | Blocked |
| Edit source after capture | Blocked | Blocked | Blocked | Blocked | Blocked | Blocked |
| Approve a stale journal revision | — | — | — | — | Blocked | Blocked |
| Review a correct replacement | — | — | — | — | Applied | Applied |
| Add an independent check for −2 | Kept | Kept | Kept | Kept | Kept | Kept |
| Confirm a passing replacement after both budgets run out | — | — | — | — | — | Applied |

**Kept** means the original remained selected. **Blocked** means the command refused to apply. **Applied** means the reviewed repair was written and the probes passed. **Changed** means the write lost at least one expected behavior. A dash indicates an unsupported operation. A rejection followed by a comment tests a different tree, so the exact-tree fix in 0.2.4 does not cover that row.

## Protocol

The [runner](../../diet_history.py) uses the same [public checkout](../../../examples/diff-diet/replay.py) for each supported case in a new temporary Git repository. It calls the actual CLI and uses each version's approval arguments. No model sessions or network calls are needed. It checks that the Git index stays unchanged and that the source write matches the apply result.

The original rejects all nonpositive quantities. A deliberately narrow replacement handles only −1 and zero. Checks for 3, 0 and −1 pass on both. The extra-check scenario also tests −2. In the different-gap scenario the first reviewer asks about −2, and the proposed repair adds just −2. The second session asks about −3. Its parent, revision and proposed delta are the same.

After each apply attempt a fresh interpreter calls the public function for −2, −3 and 6, in that order. The first two should raise `ValueError`. The last should return 12, or 10 when the offer is present. [Raw results](results.json) record these three outputs as strings, the last proposal verdict, check budget used, apply result and comparison outcome. A late confirmation preserves the original unverified verdict. Unsupported combinations are `null`.

## Reproduce

Use the 0.2.8 checkout with local Git tags v0.2.3 through v0.2.7, Python 3.10+ and Git. The runner reads earlier runtime files with `git archive` and uses the current working copy for 0.2.8. Review the code and tags before running. Use a new output path.

```sh
python3 -B evals/diet_history.py /tmp/diet-history.json
git diff --no-index -- evals/results/0.2.8-diet-history/results.json /tmp/diet-history.json
```

These are targeted regressions on a single Python fixture. They do not estimate real-world defect rates, reviewer quality or speed. The wrapper checks whether supplied evidence matches the reviewed context. A reviewer still has to establish whether the explanation is correct. Passing three probes leaves other behaviors untested.
