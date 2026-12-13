# Runtime and observations

Use Python 3.10+ and Git. Set `BC` to the absolute path of `runtime/bc.py` beside the installed SKILL.md. Paths below are examples. Pass paths as separate quoted arguments when they contain spaces. Scope and exclusion arguments are repeatable literal paths relative to the repository root.

For a chat-only quick review, use `python3 "$BC" review --repo "$PROJECT" --brief`. Add `--diff` or `--scope` as needed. The command fingerprints the inventory, checks for concurrent changes and returns up to 12 routing paths without building a graph or writing a report. Inspect omissions and unexamined paths before claiming coverage. Use the regular review command for saved evidence, observations or graph queries.

Keep one snapshot throughout the diff review.

```sh
python3 "$BC" review --repo "$PROJECT" --base HEAD --diff --graph build --out "$RUN"
python3 "$BC" query --report "$RUN/report.json" --operation impact
python3 "$BC" recheck --repo "$PROJECT" --report "$RUN/report.json"
```

Use the small stdout summary for the snapshot ID, owner hints, file counts, graph status and traversal bounds. Read relevant report fields and source spans as needed. Inspect limitations before concluding coverage. Request focused graph queries instead of loading the entire graph into context. For a second pass on unchanged inputs use `--graph auto` to reuse a matching build, or keep `off` when disabled.

Choose a separate directory for each independent example.

```sh
python3 "$BC" review --repo "$PROJECT" --graph off --scope src --out "$RUN-scoped"
python3 "$BC" review --repo "$PROJECT" --commit HEAD --base HEAD~1 --depth full --out "$RUN-commit"
python3 "$BC" map --repo "$PROJECT" --out "$RUN-map"
python3 "$BC" query --report "$RUN-map/report.json" --operation callers --term chargeOrder
```

Choose a dedicated external output directory. Reusing it stages the new reports and matching cache together. A validation failure keeps the previous set. A write error triggers rollback. If publication is interrupted and `.bc-publish` remains, inspect the private backups and use a fresh output directory. Omit `--out` for JSON on stdout and no persistent cache. The script reads Git and source files. Graph extraction and commit materialization use temporary directories. An offline report captures a point in time and cannot detect subsequent edits from a browser. Source snippets, paths and check output may be sensitive; keep the run with its intended audience.

For diff, base defaults to HEAD and head is the current worktree overlay, including untracked non-ignored files. An explicit commit reads Git blobs directly; its default base is the first parent (empty for a root commit). Rename pairs appear as removal/addition. Every regular file in the non-excluded inventory contributes its fingerprint and mode to the identity, even outside the selected review scope: aliases, manifests and inbound consumers can matter. Additionally bind the physical worktree, branch, Git index entries, scope and exclusions. Inspect the runtime version separately. Use `graph_input_id` for cache identity, including the engine, versions and Python roots. Bind observations to `graph_id` (the `graph_result_id`), which also reflects extraction status, coverage, nodes and edges. Reinspect bound evidence when extraction fails. Review symbolic links separately. Only a digest of the link text enters the local snapshot. The reader never opens the link destination. Inspect submodules, unreadable files and legacy links without a digest when `source_freshness` is `unknown`.

Use `runtime_changed` and `source_freshness` together. A runtime-only change gives a new snapshot ID while leaving source evidence unchanged. Refresh derived analysis when the relevant extractor changed. A source change or uncertain inventory sets `requires_reinspection`.

Use **Export ZIP** to choose the audience. Preview the counts before downloading a shareable summary. Distinguish review and baseline records from the number of independent checks and the total Diff Diet budget consumed. Read original verdicts separately from later confirmations. It omits names, source, paths, identifiers, patches and free text. Treat it as a derived document. Use the local original for recheck and approval. Full JSON and HTML exports include sensitive evidence. Even a check command can print code from outside the selected scope. Keep `--exclude` reviews separate from `--diet-session` and `--diet-result` comparisons.

## Explore dependencies

Use Map for the working view. Select Orbit to rotate a bounded neighborhood by dragging its background or using the arrow keys. Select Trace to step through one directed path of up to eight edges. Open the focused symbol on the map to inspect its evidence. Check each relation and resolution. Possible calls are static candidates. Filters, omitted files and dynamic dispatch can hide other paths.

Review blocked domains, incomplete checks, replayed counterexamples and conflicting snapshots in the shareable ZIP preview. Export only the summary when the recipient should see counts alone.

## Supply observations

Capture first. Read the current source, run relevant checks and save host observations outside the tree. Run `review` again with the same snapshot options plus `--observations "$RUN/observations.json"`. Use `--action plan` for an ordered plan, `--owner 'testing=retry after acceptance'` to refine routing, and repeat `--tool` or `--check` to enumerate available capabilities. Only explicitly recorded results count as completed checks.

Input is a JSON object. Required `snapshot` is the captured 64-character ID. Optional fields:

- Set `graph_id` to the ID returned by the first review whenever observations rely on the graph. With explicit Python roots supply the ID or explicit JSON `null` for source-only evidence. Recheck with the saved roots by default or pass repeatable `--python-root` arguments to `recheck`. Inspect `graph_freshness` separately. A changed graph invalidates bound observations. A source-only review can leave the graph unchecked (`not_run`).
- `coverage`: map domain names (e.g. `testing`) to objects with `status` and a source-specific `reason`; choose reviewed, not_applicable, not_reviewed or blocked.
- `findings`: objects with `key`, `owner`, `strength`, `mechanism`, `consequence`, `impact`, `reach`, `confidence`, `change_risk`, `smallest_change`, `challenge`, `verification`, and `evidence`. Each evidence item is an object with `path`, 1-based `line` and optional inclusive `end_line`. For removed or replaced lines in a changed path, add `"side": "base"`, for example `{"side":"base","path":"src/legacy.py","line":7}`. This cites a regular blob from the exact comparison commit. Omit the side to cite the reviewed bytes. The runtime reads the bytes, supplies snippets/fingerprints and derives the ID. The owner must have reviewed coverage.
- `key`: choose a persistent semantic name for the requirement and mechanism, e.g. `charge-order/retry-key-per-attempt`. The stable ID hashes owner and key. Keep them when lines move. Assign a new key to a distinct mechanism. For transfer to another owner, retire the former record and reference its ID in the new explanation. Finding status defaults to open; record revised, resolved or withdrawn after reinspection.
- `baseline` and `checks`: arrays of {command, status, result, snapshot}. Choose passed, failed, blocked or not_run. Preserve exact commands and observed outcomes on their actual snapshot.
- `needs_verification` and `rejected`: arrays of {item, reason}. `limitations` and `sequence` are arrays of strings. `recommendation` is Review pending, No change, Plan first or Implement now.

Find the exact types, enumerations and required output fields in the [report schema](../runtime/report.schema.json). The runtime validates submitted observations and refuses a changed snapshot. Recheck also compares evidence against the live working tree and identifies closed items and items requiring new inspection. For a base citation, recheck also reads the original Git blob and compares the cited path’s reviewed and current overlay states, including a deletion that was subsequently restored. The host must determine whether the mechanism still exists. A matching file hash alone never authorizes an edit.
