# Local structural graph

Run the entry point inside the installed `better-codebase` skill. Set `BC` to its absolute `runtime/bc.py` path, `PROJECT` to the reviewed Git worktree and `RUN` to a directory outside that worktree.

## Build and explore

```sh
python3 "$BC" review --repo "$PROJECT" --diff --base HEAD --graph build --out "$RUN"
python3 "$BC" query --report "$RUN/report.json" --operation find --term pricing
python3 "$BC" query --report "$RUN/report.json" --operation dependencies --term pricing_total
python3 "$BC" query --report "$RUN/report.json" --operation callers --term pricing_total
python3 "$BC" query --report "$RUN/report.json" --operation references --term pricing_total
python3 "$BC" query --report "$RUN/report.json" --operation path --term checkout_charge --target pricing_total
python3 "$BC" query --report "$RUN/report.json" --operation impact --limit 40
```

For extra Python import roots, append `--python-root lib --python-root tools/runtime` to `review` or `map`. Choose directories containing captured Python files relative to the repository. The repository root and `src` remain available. Each distinct set of roots has its own cache identity. Check possible bindings against the launch command. A nested script and a module run can import different files. The parser inspects source without running the entry point or evaluating changes to `sys.path`.

Give a standalone `map` a separate output directory. Reuse the review directory with `--graph auto` and matching snapshot options to reuse its cache. A content checksum detects accidental changes to the cache. Keep the cache in a trusted directory.

Read `impact.path_coverage` for indexed starting paths, represented starting paths and potential consumer paths. Read `impact.indexed_candidates` for likely changed declarations and distinct direct consumer paths before traversal limits. Under a tight budget, the query rotates across paths, prioritizes declarations near changed lines and reserves space for distinct caller files before repeated call sites. Compare `impact.direct_consumers_shown` with `impact.indexed_candidates.direct_consumer_paths`. For an edited helper, the traversal reserves room for a local caller and its external consumer when the budget permits. These hints approximate edits inside function bodies. Inspect the actual diff. Select **Expand indexed impact** in a truncated overview for a two-hop view across all indexed changed paths. This leaves the saved result and its coverage warnings intact.

Use node IDs from `find`. The example IDs come from the shipped pricing fixture. A file path selects all its indexed symbols. Dependencies follow outgoing edges. References follow incoming edges. Callers select incoming call relations. Impact follows incoming edges for up to two hops from changed paths or the requested path. Paths follow outgoing edges for up to four hops. Query results include source locations, uncertainty and truncation. The result budget is 1–500 nodes and up to four times as many edges. Search both revisions directly for deletions.

Use `review --graph off` to skip extraction. Choose a fresh output directory if a skipped or unavailable build would leave a cache from an earlier run alongside the report. The runtime refuses to publish that combination and leaves the old cache in place. Auto reuses an exact cache hit or builds a graph for up to 2,000 inventoried files. It skips empty or larger inventories. `map` and `review --graph build` always request a rebuild. `--timeout` sets the per-process timeout. Saved queries use the report's captured snapshot. Omit `--out` to emit JSON on stdout without a persistent cache.

Read `impact.traversal` alongside `graph.coverage`. A partial result preserves known nodes and lists changed paths missing from the current graph. Inspect `bounds_hit`, the starting-node count and the node, edge and depth limits when a walk is truncated. `exhausted_index` applies only to reachable candidates in the extracted graph. Older reports can lack traversal diagnostics. With graph off, continue the snapshot, direct observations, report and recheck workflow.

## Parsers and coverage

Better Codebase owns the extraction rules, project index, directed multigraph, query traversal, cache and report. Each parser reads source text from a private copy of the captured bytes. The engine never imports the reviewed Python packages or loads application plugins. It uses local toolchains and needs no account, keys, graph database or service.

| Language | Parser and local requirements | Extracted relationships and boundaries |
| --- | --- | --- |
| Python (`.py`, `.pyi`) | The running Python interpreter's standard-library `ast`. | Files, functions, nested functions, classes, explicit imports, aliases, package re-exports, references and candidate calls. Import lookup uses repository-root and conventional `src/` layouts. Runtime path modifications, wildcard imports, dynamic dispatch, transient lambda/comprehension scopes and third-party modules require direct inspection. |
| JavaScript and TypeScript | Node.js and the supported local TypeScript 5.9.3 compiler. | The bundled extractor uses the compiler parser/checker on JS, JSX, TS, TSX and their module variants, with source-root-confined tsconfig/jsconfig aliases and extends. Module imports, re-exports, lexical bindings and call sites are source-backed. Dynamic resolution and external consumers need source confirmation. |
| Ruby (`.rb`) | Ruby with the standard-library Ripper parser. | The bundled extractor indexes definitions, lexical containment, literal relative imports and candidate method calls. Dynamic dispatch and external load paths can leave targets unresolved. |

Python works with the base runtime alone. To configure an explicit TypeScript installation outside the reviewed repository:

```sh
npm install --prefix "$TOOLS" --no-save --no-package-lock --ignore-scripts typescript@5.9.3
export BETTER_CODEBASE_TYPESCRIPT="$TOOLS/node_modules/typescript/lib/typescript.js"
```

Set `TOOLS` to an external tools directory first. On Windows set the same environment variable to the absolute path of that file. The adapter can also discover a compatible external npm-layout `tsc` on PATH. It locates the compiler from that path without running the launcher. An explicit compiler path overrides discovery. The adapter verifies the compiler artifact it loads. Read `graph.versions` for the actual parsers used or reasons they were unavailable. Installations and project-local hooks are never added by the graph command.

Compare `graph.coverage.extracted_inputs`, `unparsed` and `inventory_only`. The last group includes manifests, documentation and unsupported source languages. Parser failures mark incomplete coverage; available languages still contribute their rows. Searches, source reads and relevant checks remain available even with an empty graph. A file inventory alone is not a structural analysis.

For Python named imports, inspect the package binding before considering a same-named submodule. An explicit submodule load can change the package namespace. Check the import order in source when the extractor reports an ambiguous binding. See the [Python import statement](https://docs.python.org/3/reference/simple_stmts.html#import) and [submodule binding rules](https://docs.python.org/3/reference/import.html#submodules).

## Evidence and freshness

Inspect [the graph contract](../runtime/graph.schema.json). Ordered edge records retain distinct relations and call sites, direction, origin, target resolution, path, available location, content fingerprint, producer, extractor version and snapshot. Syntax records describe observable structure. Static bindings can be resolved, possible, or unresolved. Confirm runtime behavior and requirements separately. A test importing a symbol, executing it in one run and asserting the relevant contract provide different evidence. An absence of incoming edges cannot establish dead code.

The normalized cache is `graph-cache.json` under the explicit output directory. Its identity includes the source snapshot, engine files, schema and language versions. The snapshot binds the worktree, branch, index, working bytes, manifests, scope and exclusions. Each change rebuilds all included sources and revisits unchanged callers. An incompatible or foreign cache triggers fresh extraction. Changed bytes, parser failures and timeouts produce explicit diagnostics. Temporary input copies and parser scratch files are removed after the build. The saved report remains a historical observation until explicitly refreshed.

Run the graph regression suite with the standard library:

```sh
python3 -m unittest discover -s tests -p 'test*graph*.py' -v
```
