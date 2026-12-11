# Safe implementation protocol

Use this protocol only after the user has selected findings or explicitly approved a bounded change scope.

## Preconditions

Before editing:

1. Run `recheck` against the prior report. Re-read the current evidence, public contract and mechanism. Record resolved or withdrawn findings and bind revised findings to the new snapshot. Resolve the exact files and public surfaces in scope.
2. Inspect repository instructions and preserve unrelated user changes.
3. Record the baseline test, lint, type-check, build, or benchmark result.
4. Identify the observable behavior and contracts that must remain stable.
5. Add the smallest characterization test first when critical behavior lacks protection.

Stop at a plan when the intended behavior is ambiguous, the selected change requires product judgment, or the baseline cannot distinguish safe refactoring from regression.

## Change sequence

1. Separate behavior changes from refactoring.
2. Make one independently reviewable structural change at a time.
3. Keep adapters or compatibility layers only when they reduce migration risk and have a removal condition.
4. Update callers in a bounded order; avoid repository-wide rewrites when an incremental path exists.
5. Run the narrowest relevant verification after each step.
6. Run the full relevant baseline before declaring completion.

Prefer deletion, inlining, relocation, or a small named extraction over introducing a new framework, pattern, layer, or dependency.

## Contract protection

Do not change these without explicit approval and dedicated verification:

- exported or public APIs;
- persisted schemas and migrations;
- wire formats and event contracts;
- authentication or authorization behavior;
- ordering, retry, idempotency, or transaction semantics;
- documented error behavior;
- supported runtime and dependency versions.

## Performance changes

Keep the workload, environment, and measurement method comparable. Record before and after results, including variance when meaningful. If the signal is inconclusive, revert the performance-specific complexity or report the result as inconclusive.

## Dependency changes

Read official release notes and migration guidance, verify current runtime support, inspect advisories, update the lockfile with the native package manager, and run the affected integration surface. Do not mix unrelated major upgrades.

## Stop conditions

Stop implementation and report the blocker when:

- tests reveal the requested refactor changes intended behavior;
- a public contract must change unexpectedly;
- generated or vendored files would need manual edits;
- the migration expands beyond the approved scope;
- verification requires credentials, production data, or destructive operations not authorized by the user;
- the proposed abstraction is no longer simpler than the duplicated or local code.

## Completion report

For a refactor, inspect the finished diff against the maintenance problem that motivated it. Trace the same plausible next change through the old and new code. Identify which places still need to change together. If the original difficulty remains, improve the patch within scope or state the remaining limitation.

List changed files, behavior preserved or intentionally changed, verification commands and results, deferred findings, and any rollback or follow-up requirement.
