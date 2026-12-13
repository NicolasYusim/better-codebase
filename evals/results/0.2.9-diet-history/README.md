# Can one passing run erase a failure?

The same checkout patch passed a check for −1 and failed it for −2. Version 0.2.8 could still apply that exact tree. A fresh call to `charge(-2)` then returned −4. Version 0.2.9 kept the original guard, which raised `ValueError`.

## What changed

The [runner](../../diet_history.py) exercised **74 supported combinations across seven runtimes**. All 48 results from the [original study](../0.2.8-diet-history/README.md) matched the published data. The eight extra cases below target the two most recent releases. The first twelve cases also preserved the tested behavior in 0.2.9.

| Additional scenario | 0.2.8 | 0.2.9 |
| --- | --- | --- |
| Fail, then pass on the same tree | Applied, returned −4 | Unverified, original retained |
| Pass, then fail and confirm the earlier pass | Applied, returned −4 | Confirmation refused |
| Fail, then pass and confirm the later pass | Applied, returned −4 | Confirmation refused |
| Fail, then fix the code on a different tree | Repair applied | Repair applied |
| Flag a pending replacement and try stale evidence | Unsupported | Confirmation refused |
| Flag a pending replacement after both budgets run out | Unsupported | Confirmation refused |
| Choose the wrong session for an identical checkout | Wrote to the other checkout | Write refused |
| Start a fresh capture with a stable input and a corrected guard | Repair applied | Repair applied |

Across the 18 shared cases, 0.2.8 preserved the three probed behaviors in 15 and 0.2.9 in 18. Both copies in the wrong-checkout case behaved correctly. That case measures destination separately. The two additional pending-flag cases passed on 0.2.9.

## Protocol and limits

Each case starts from the [public checkout fixture](../../../examples/diff-diet/replay.py) in a temporary Git repository. The narrow guard rejects only −1 and zero. An extra command reads a number from a separate file. The runner deliberately changes that input between attempts, leaving the command, captured assets and candidate bytes unchanged. This models variable external data. No session files are edited. The control changes the implementation to a full range check. The recapture control tests the full guard against −2 in a new session.

For a pending flag, the runner checks that the revision advances, budgets and attempts stay unchanged and confirmation using the earlier preview fails. For a destination mismatch, it creates two identical sessions and supplies the first checkout as the intended destination when the CLI supports it.

The [recorded results](results.json) include the last proposal verdict, check count, apply outcome and fresh observations at −2, −3 and 6. The last verdict can differ from the selected attempt. `range_checks` covers proposals in the final capture. `wrong_checkout_written` records a separate destination error. A null cell means the command was unavailable or the case falls outside the comparison. The runner checks the Git index and the actual working bytes after apply.

These are targeted regressions on one Python fixture. They do not estimate field failure rates. A passing run cannot establish behavior for every input or validate the reviewer's explanation.

## Reproduce

Use Python 3.10 or later and Git with tags v0.2.3 through v0.2.8 available locally. Review those runtimes before execution. Run from a clean 0.2.9 checkout with a new output path. Earlier runtimes come from local Git archives. The current runtime comes from the working tree. No network or model sessions are required.

```sh
python3 -B evals/diet_history.py /tmp/diet-history-029.json
git diff --no-index -- evals/results/0.2.9-diet-history/results.json /tmp/diet-history-029.json
```

Use `--through 8` to reproduce just the earlier study with v0.2.8 from its tag.
