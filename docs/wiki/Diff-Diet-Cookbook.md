# Reduce a patch without losing the behavior it protects

## Preview a smaller patch

```text
$better-codebase diet preview my checkout change. Keep the public error type and message. Check positive, zero and negative quantities through the public caller. Leave the checkout unchanged.
```

Keep the contract and test scripts outside the candidate tree. Start from the [sample contract](https://github.com/NicolasYusim/better-codebase/blob/v0.3.3/skills/better-codebase/references/diff-diet.md#capture-requirements-and-the-original). Use a new external directory for each session. Keep checks independent of the proposed implementation.

## Flag a gap after acceptance

Set `BC` to the runtime's `bc.py` and `SESSION` to the private session directory. Inspect `diet show` and copy its selected snapshot into `SNAPSHOT`.

```sh
python3 "$BC" diet show --session "$SESSION"
python3 "$BC" diet flag --session "$SESSION" --snapshot "$SNAPSHOT" \
  --reason "Negative quantities remain untested"
```

A flag spends no proposals. It suspends application of that selection. A recheck cannot clear a reviewer flag. Review an actual replacement independently or recapture with stronger checks.

## Recheck a changing input

Use one small nonsensitive `case_file` per check and pass `{case}` as a whole argument. After a change, inspect the selected snapshot, current journal revision and recheck cost again. Use the values you just inspected.

```sh
python3 "$BC" diet recheck --session "$SESSION" --snapshot "$SNAPSHOT" --expect-revision "$REVISION"
```

Format 8 retains declared baseline cases, failures, additional cases verified on a selected reduction and known unfinished cases. If a recheck cannot fit the budget, start a new capture with the required data.

## Before applying

Read `selection_status`, `selection_gaps` and `application.patch`. Confirm the exact repository, selected snapshot, revision and approval digest from the same preview. Keep the checkout idle. [Application and recovery commands](https://github.com/NicolasYusim/better-codebase/blob/v0.3.3/skills/better-codebase/references/diff-diet.md#recover-or-apply).

---

[Wiki home](Home.md) · [Demo](https://nicolasyusim.github.io/better-codebase/) · [Release notes](https://github.com/NicolasYusim/better-codebase/releases/tag/v0.3.3)
