# Diff Diet

Use Git with object-format and shallow-fetch support and the Python interpreter supported by the bundled runtime. In the commands below, set `BC` to the absolute path of `runtime/bc.py` in the installed orchestrator.

## Capture requirements and the original

Agree on the behavior, public contracts, literal file scope and checks with the requester. Inspect callers, configuration, exports and error paths. Include unchanged public consumers in the contract. Use [Better Testing](../../better-testing/SKILL.md#challenge-independent-acceptance-checks) to challenge the assertions before capture. List unresolved scenarios in `limitations`. Keep a minimal original when a reduction adds no value.

Write a UTF-8 contract outside the repository. For example, put `contract.json` next to an independently authored `verify.py`. Keep these files and the session outside the proposing agent's writable scope. Pass only the current source, intended behavior and bounded proposal request to that agent.

```json
{
  "task": "Reject nonpositive checkout quantities.",
  "intended_behavior": "Keep positive prices and raise the documented error for zero and negative quantities.",
  "scope": ["pricing.py"],
  "criteria": {"invalid": "Reject zero with ValueError.", "negative": "Reject negative quantities with ValueError."},
  "contracts": {"public": "The unchanged checkout.charge caller returns the existing positive total."},
  "consumers": ["checkout.py"],
  "protected": ["tests/test_pricing.py"],
  "assets": ["verify.py"],
  "checks": [
    {"id": "invalid-checkout", "covers": ["invalid"], "argv": ["{python}", "-I", "{checks}/verify.py", "invalid"]},
    {"id": "negative-checkout", "covers": ["negative"], "argv": ["{python}", "-I", "{checks}/verify.py", "negative"]},
    {"id": "public-checkout", "covers": ["public"], "argv": ["{python}", "-I", "{checks}/verify.py", "public"]}
  ],
  "limitations": []
}
```

Use distinct IDs across criteria and public contracts. Write commands as argument vectors. The runner expands `{python}` to its interpreter and `{checks}` to the temporary copy of the frozen acceptance assets. Each command starts in a fresh directory materialized from exactly one content tree. Select a behavioral check for each requirement and public contract. Include relevant repository tests and their fixtures/configuration in `protected`. Independent check assets stay outside the candidate sources. Declared check coverage records the host's justification. Read the assertions before relying on their exit codes.

```sh
python3 "$BC" diet capture --repo "$REPO" --base HEAD --contract "$PRIVATE/contract.json" --session "$SESSION" --max-attempts 3 --max-checks 40 --timeout 60
```

Use a **new external directory** for `SESSION`. The default comparison is HEAD to effective working bytes. Set `--base` to the intended comparison commit when the patch also includes committed changes. Capture freezes the base, current HEAD, branch, index contents, staged-only bytes, and working bytes of tracked and non-ignored untracked files. The scoped patches describe base-to-effective variants. The full-tree snapshots include unrelated changes for realistic consumer checks. The session contains private source and base Git objects. Protect it accordingly.

To reuse a graph, first run `python3 "$BC" map --repo "$REPO" --base HEAD --out "$MAP"` on the same full working snapshot, then add `--graph "$MAP/graph-cache.json"` to capture. The decision record retains a bounded reverse impact result. With a missing, stale or unavailable graph, inspect consumers directly. Independently verify likely graph edges in source.

## Replay failing inputs

For checks with changing data, select one small, nonsensitive input file per check. Set `case_file` to its real absolute path outside the checkout and pass `{case}` as one whole argument in `argv`. For example, generate this entry in the external contract.

```python
check = {
    "id": "range",
    "covers": ["negative"],
    "case_file": str((private / "quantity.txt").resolve()),
    "argv": ["{python}", "-I", "{checks}/verify.py", "{case}"]
}
```

Read the input from the final argument in the independent verifier. Capture with the original behavior checked. Diff Diet retains private copies up to one MiB per input and supplies an isolated copy on every run. After each failed candidate, replay every distinct failing input for that check against later candidates. Inspect `case_sha256` and `replay_of`. Replays spend the same check budget. Missing or changed retained bytes and exhausted budgets cannot verify a repair.

Treat the entire session as private. Direct absolute regular files in other command arguments are fingerprinted, without copying their contents. A replacement cannot be accepted while a previous failing fingerprint is missing from the passing inputs. Restore the failing input or recapture with stable checks. Random seeds, files opened internally, network responses and implicit environment data are outside this guarantee. Freeze them as assets or record an explicit limitation.

## Recheck the selection

For format 7 and later captures, expect a replay of the declared baseline case, even when it passed, and each distinct failing case for the same check. A matching current run can satisfy that case once. If a later attempt exposes a failing input, inspect the earlier selection again. Treat `selection_status: unverified` as a stop for applying or publishing the comparison, even when the original decision said `accepted`.

For new format 8 sessions, keep additional declared cases verified on an accepted or pending replacement and during a selection recheck. Retry unfinished declared cases with known bytes, including timeouts. A timeout leaves a question open. A failure on a different declared case indicates a behavior difference. Treat contradictory outcomes on the same candidate, check and declared inputs as instability. Keep the conservative conflict rule for commands without a declared case.

Read `recheck_cost` in the preview to plan a recheck. It counts the current run and distinct retained cases, assuming each current input can be checked. If the budget cannot cover the plan, recapture. The command spends nothing on an insufficient plan. Check current inputs again before application. If an external argument or case file differs from all passing inputs of the latest selected batch, restore the verified bytes or recheck. A historical report cannot establish live input freshness.

Read `selected_snapshot` and `journal_revision` from `diet show`. Pin both values for this operation.

```sh
python3 "$BC" diet recheck --session "$SESSION" --snapshot "$SNAPSHOT" --expect-revision "$REVISION"
```

Inspect `rechecks` and the new selection status. This operation spends checks and advances the journal revision. It leaves the proposal count and working tree unchanged. Review the new application patch and approval digest. A recheck cannot clear a reviewer flag or conflicting outcomes. If checks are exhausted, a required input cannot be restored, or an older journal lacks the necessary evidence, start a fresh capture with the known cases. Keep the original until a replacement earns approval.

## Preview a proposed reduction

Restore a private copy of the currently selected candidate. Give the proposer access to **this copy only**. Keep the contract, original checkout, session, acceptance scripts and subsequent candidates outside its permissions.

```sh
python3 "$BC" diet restore --session "$SESSION" --variant reduced --out "$PREVIEW"
```

Have the host produce a Git patch relative to the **selected variant**, with paths starting at the repository root. Use `git diff --binary` in a disposable checkout or equivalent unified diffs. Use the actual patch bytes for the challenge. Inspect the proposed code and affected contracts. Reject deleting or weakening assertions, erasing a requirement, hiding complexity through minification or moving it to another module. Consider a smaller alternative. Entrust a significant change to an independent reviewer with direct source access when available.

Save the rationale and patch digest as UTF-8 proposal JSON. Compute the digest with `python3 -c "import hashlib, pathlib, sys; print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())" "$DELTA"`.

```json
{
  "purpose": "The private wrapper runs the quantity check before pricing.",
  "reduction": "Inline its single call into total and keep the same ValueError.",
  "requirements": ["invalid", "negative", "public"],
  "challenger": "Keep the signature and verify both zero and negative quantities through checkout.charge.",
  "verdict": "try",
  "patch_sha256": "<hex digest of the proposed delta>"
}
```

Use `verdict: reject` to log an independently rejected suggestion. Use `try` to evaluate a bounded reduction. If a new gap emerges after capture, include a proposal field such as `"limitations": ["The new rounding branch has no independent check."]`. A passing candidate with a declared gap stays `unverified`. A failed check still rejects it. For a stronger suite, start a fresh capture and replay the original and proposals against the same frozen checks. Never edit a captured asset in place.

```sh
python3 "$BC" diet propose --session "$SESSION" --proposal "$PROPOSAL" --patch "$DELTA"
python3 "$BC" diet show --session "$SESSION"
python3 "$BC" diet show --session "$SESSION" --compare-structure
```

Inspect `check_conflicts` in `diet show` when a check passes and fails on the same tree within a capture. A failure rejects that attempt. A later pass stays unverified and an earlier passing attempt cannot be confirmed. Stabilize changing inputs and recapture to retry that tree. A different repair can still earn acceptance. Timeouts and blocked commands do not establish a behavioral failure.

Each attempt has a journal entry and a retained delta patch. A failed check rejects the candidate. A blocked/timeout check, missing coverage, exhausted check budget or declared unverified scenario retains the previous variant. Protected paths and conventional test files are closed to automatic reduction. Budget includes original checks. Inspect captured stdout, exit codes and snapshot IDs in `comparison.json`. Passing the agreed checks establishes only the behavior they observed. Zero reductions are a complete result.

On POSIX each command has its own process group. The runner requests termination, allows up to 250 milliseconds for shutdown, then kills remaining group members. A process that deliberately creates another session can escape the group. On Windows a launcher joins a Job Object before starting the check. If the host disallows assignment, the check is blocked. Inspect the timeout reason and the first 32 KiB of combined output in the check record. Shield untrusted commands with separate OS isolation.

Record missing checks in `limitations` even with `verdict: reject`. Once the patch produces a tree, the gap follows that tree for the entire capture, including a rejection before checks run. Changing the patch text, explanation or parent cannot clear it. A rejection without a declared gap or an attempt that produced no tree adds no such restriction.

Check the entire history before applying a selection or using it in a review report. A gap declared for the selected tree after acceptance blocks both operations. Use `show` to inspect the history and `restore` to recover files. A recorded acceptance describes that attempt only. You can still propose a different tree after a late warning. If a legacy journal already accepted a retry despite a known gap, retain the original and start a fresh capture with stronger checks.

## Flag a gap after selection

Save the full `selected_snapshot` from the preview you actually reviewed. If you discover a missing check later, use that exact ID. A mismatch means the selection has changed. Inspect the new selection before retrying.

```sh
python3 "$BC" diet flag --session "$SESSION" --snapshot "$SNAPSHOT" \
  --reason "Negative quantities remain untested"
python3 "$BC" diet show --session "$SESSION"
```

Check `selection_status`, `selection_gaps` and `flags`. The accepted attempt stays in `decisions`. Its selection becomes `unverified`. Use `--requirement ID` to identify an affected criterion or public contract. Each distinct reason and requirement for that tree increments `journal_revision` once. No patch, extra attempt or check is required. A flag and an apply use the same session lock. If the session is busy, inspect the outcome before retrying. A flag never undoes an earlier apply.

Keep the reason specific and free of personal or confidential details. Reports can include it. Use 0.3.2 or later for new format 8 captures. Older journals retain their existing check schedules. Recapture to enable selection rechecks. Open earlier sessions directly. If a format 3 approval relied on numbered flags, recover the files and recapture with a new independent review. If an earlier runtime silently replaced a flagged selection, inspect the history and recapture with stronger checks. Use `restore` to recover retained files even when the check history is incomplete.

## Review a replacement

Keep the original gap on its tree. Review the actual replacement against each entry in `review_gaps`, including previously addressed cases. A materialized proposal records its declared limitations against the affected requirements, even on an immediate rejection. A flag without a requirement applies to the whole contract. Explain why an unrelated requirement remains safe. Dropping it from the next proposal cannot remove the gap. A comment, formatting edit or unrelated change cannot establish that a behavior was fixed. If a new test is needed, start a fresh capture with stronger checks on both variants.

Keep a separate JSON file under reviewer control. Fill in the selected parent, revision and `review_context_sha256` from the reviewed `diet show` result. Use the SHA-256 of the exact delta bytes. Key each explanation by the full `id` in `review_gaps`. The ID binds the reason, affected requirements, tree and capture. Replace all placeholders below.

```json
{
  "parent_snapshot": "<full selected_snapshot>",
  "journal_revision": 3,
  "patch_sha256": "<SHA-256 of the reviewed delta>",
  "review_context_sha256": "<review context digest>",
  "evidence": {"<gap id>": "The restored quantity < 1 guard rejects −2 before multiplication."}
}
```

```sh
python3 "$BC" diet propose --session "$SESSION" --proposal "$PROPOSAL" \
  --patch "$DELTA" --resolution "$REVIEW"
```

Omitting the review keeps a passing replacement unverified. A failed check still rejects it. Even a reviewed patch cannot select the exact flagged tree. The runtime binds the review to the patch, parent, revision, original tree, base, index, frozen contract, acceptance assets and ordered journal. The digest excludes local paths, timing and optional structure analysis. The host must enforce reviewer independence and assess the explanation. Keep the session and reviewer file outside the proposing agent's write access.

## Flag a pending replacement

Use the ID and full `snapshot` of a decision with `awaiting_review` whose parent is still selected. Keep the selected parent and the original verdict. Recording a new gap advances the revision and invalidates prepared evidence without using a check or an attempt.

```sh
python3 "$BC" diet flag --session "$SESSION" --candidate "$CANDIDATE" \
  --snapshot "$CANDIDATE_SNAPSHOT" --reason "Check quantities below -1" --requirement negative
```

Supply the selected snapshot without `--candidate` to flag the current selection. Review every gap before accepting a different replacement. The exact flagged tree remains blocked.

## Confirm a checked replacement

When `awaiting_review` is true, inspect the retained candidate patch and its complete passing checks. Prepare the same independent review JSON using the **current** preview context, revision and selected parent, plus the candidate proposal's `patch_sha256`. Use the candidate ID from that preview.

```sh
python3 "$BC" diet resolve --session "$SESSION" --candidate "$CANDIDATE" --expect-revision "$REVISION" --resolution "$REVIEW"
```

Read the new preview before approving it. Confirmation adds a `resolutions` event and increments the revision. It keeps the initial verdict and spends no attempts or checks. A different parent, an exact flagged tree, incomplete coverage, a timeout, a failed or blocked check, or a contract limitation prevents confirmation. Capture again to test stronger checks.

## Check the journal when reporting

On the matching original checkout, attach the session directly. Optionally compare a previously saved export against it.

```sh
python3 "$BC" review --repo "$REPO" --base HEAD --diff --diet-session "$SESSION" --out "$RUN"
python3 "$BC" review --repo "$REPO" --base HEAD --diff --diet-session "$SESSION" --diet-result "$EXPORT"
python3 "$BC" recheck --repo "$REPO" --report "$RUN/report.json" --diet-session "$SESSION"
```

Use the captured base if it differs from HEAD. An outdated or unrelated comparison fails the second command. Inspect `diet show` and review changes before re-exporting. A flagged selection blocks both application and report validation. Once a different tree is selected, the Variants view shows the earlier flag alongside its accepted attempt.

Treat `--diet-result` alone as historical evidence. An offline copy cannot see later flags. A plain `recheck` can return `same_snapshot` when source bytes match but a new flag exists. Include `--diet-session` to check the journal and the full capture too. Inspect `review_snapshot`, `diet_source_freshness`, `diet_journal` and `requires_reinspection`. A stale journal fails the command. Computing optional structure can change `structure_freshness` without invalidating the approved patch. Export an excluded scope separately because the entire comparison can contain arbitrary check output. Use `diet apply` against the live session for the final check.

## Recover or apply

Use the same checkout and preview again after upgrading. New source IDs exclude the runtime release. Earlier 0.2.x capture digests are checked against their original format. Before writing, Diff Diet applies the patch in a temporary tree with the checkout's Git settings and compares the resulting bytes and modes. If conversion differs, reconcile the local attributes and recapture. On a write error, inspect the checkout and retained snapshots. Recovery attempts to undo only files that still match the expected writes. Avoid concurrent edits during application.

Use `show --compare-structure` to extract both immutable variants locally and record added or removed symbols and directed relations. The report includes counts and up to 40 examples per group. Read the capture limitations before interpreting missing relationships. If another candidate is accepted, refresh the comparison for the new selected snapshot.

```sh
python3 "$BC" diet restore --session "$SESSION" --variant original --out "$RESTORED_ORIGINAL"
python3 "$BC" diet restore --session "$SESSION" --variant reduced --out "$RESTORED_REDUCED"
python3 "$BC" diet restore --session "$SESSION" --variant index --out "$RESTORED_STAGED"
python3 "$BC" diet apply --session "$SESSION" --expect-repo "$REPO" \
  --expect-snapshot "$SNAPSHOT" --expect-revision "$REVISION" --expect-approval "$APPROVAL"
```

Distinguish the base-to-original and base-to-final comparisons from the **Changes to apply** view. Review `application.patch`, the actual original-to-selected edit. Inspect its bytes separately if `application_lossy` is true. An empty application patch means no edits.

Set `REPO` independently to the intended local checkout root, even for older sessions. Identical copies can share a portable approval. The required `--expect-repo` argument verifies the destination under the session lock. Pin `SNAPSHOT`, `REVISION` and `APPROVAL` to the full `selected_snapshot`, `journal_revision` and `approval_sha256` from the preview the user approved. The approval also covers the exact application bytes. Digests check consistency. They cannot authenticate the reviewer or authorize a write by themselves. Run `diet show` and obtain approval for a fresh preview of a legacy capture. Never refresh them automatically on failure. Review the new comparison and obtain approval again. The session lock covers verification and the write.

Restore requires a new directory outside both the source and session. Each restore materializes the complete corresponding file tree, including tracked file modes that the filesystem can represent. The `index` variant recovers separately staged file contents. `apply` is the explicit write operation on the original checkout. Use it within an authorized implementation scope. It checks branch, HEAD, Git index and working bytes, preflights the delta and applies only the original-to-selected change to the working tree. It leaves the index intact. Reapplying the same selected bytes is idempotent. If the checkout drifts, capture a new session.

Apply checks every path in the original and selected trees, including files hidden by new ignore rules. It also checks current Git-visible paths for external edits. When a candidate changes an ignore file, Git evaluates previously ignored names against the proposed rules before apply. If those rules expose an existing file outside the retained trees, inspect that path and capture a new session with the intended inputs. Sessions captured with 0.2.0 use the same retained Git trees and require no conversion.

The external directory contains `state.json` (authoritative session), `objects.git/` (self-contained local Git objects), `acceptance/` (frozen assets), `candidate-N.patch`, `original.patch`, `reduced.patch`, `application.patch`, `decisions.json` and `comparison.json`. `show` regenerates the last five exports. Read `decisions.json` for attempts and `comparison.json` for the full history including flags.

The runner materializes Git-visible files. Ignored dependencies, service state and external environments require explicit provisioning by the check owner. Sparse checkouts, unmerged entries, submodules and external symlinks need direct inspection. A clone of repository files and a separate cwd provide working-tree isolation. For untrusted executable code, supply an OS sandbox or separate account with no write access to the source checkout, canonical checks or session. The runtime runs trusted check commands with the permissions of its process. If execution requires unavailable isolation or dependencies, keep that scenario unverified.
