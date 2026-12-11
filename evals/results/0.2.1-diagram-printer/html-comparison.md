# HTML print job preview

For the quality of the HTML follow-up, I would keep **C, B, A, C, A and A** in blocks 1 through 6. That makes three selections for A, one for B and two for C. B had no patch in block 3. Of 18 scheduled variants, 17 passed acceptance. Each of these 17 HTML patches also applied independently to the original project, passed the same full acceptance checks and produced a byte-for-byte identical example. In this series we found no patch conflicts or dependencies on new functions from the preceding refactoring. [Checks on the original kata](html-on-baseline.json) · [Patch replay results](replay-summary.json)

In all 17 accepted refactorings, the only application file changed was `physical_printer.py`. Each HTML developer received a byte-for-byte copy of the original `diagram_printer.py` and extracted the calculation of the route and destination filename shared by print and preview. All produced the same visible result. Even the raw HTML string matched for 15 variants. Patches 04-A and 04-C added four line breaks. The choice came down to the shared function's interface and which tests could detect actual printing diverging from what the preview promised. [Gallery](outputs/index.html) · [Exact patches and SHA-256 hashes](outputs/manifest.json)

## How the patches were compared

In all three conditions the HTML developer received the same task in a fresh session, starting from the respective participant's accepted refactoring. A, B and C identify the preceding workflow. A used a plain review, B used Better Codebase without the graph, and C used it with the graph. The selection considered correctness, ease of changing routing later, agreement between preview and print, and behavior verified by the tests. Time and token usage played no part. [Task](../../experiments/diagram-printer/prompts/followup.md) · [Comparison criteria](../../experiments/diagram-printer/comparison.md)

In the original implementation, `_get_target_filename` supplies the home directory and `tempfile.tmp` as defaults. The `_print_diagram` method selects a route by case-sensitive `file_type` and appends `.xls` only to a spreadsheet filename lacking that exact suffix. The preview must make the same decisions, show the source and destination paths as escaped text, and avoid accessing devices. [Original code](../../cases/refactoring/diagram-printer/repo/diagram_printer.py) · [Independent checks](../../experiments/diagram-printer/checks.py)

To test the participant's own tests, I made a clean copy of each accepted result for each trial. I ran only test files added or changed during the HTML phase, first on the participant's unmodified implementation and then with each of four changes applied separately.

1. Return `html.unescape(result)` from the preview.
2. Drop the final `.xls` from a displayed `.XLS.xls` and analogous mixed-case endings.
3. Replace `Physical` with `physical` in the preview string.
4. Leave the preview unchanged. On entry to the actual `_print_diagram`, replace only the `filename` argument with `str(filename) + ".wrong" if filename else "wrong-target"`. Printing then receives a different name while the screen still shows the correct one.

The standard replay of complete patches separately runs the upstream tests, full pytest discovery and independent tests. The observations about Windows are based on the path strings in the patches and checks with the standard `ntpath` module during replay. [Replay script](replay.py)

## Block 1 — C, with B the closest alternative

- **C** directly tests what the preview promises. For each set of parameters, the test reads the visible text, runs the actual `_print_diagram` branch with test doubles for the handlers, and checks the destination path they receive. This would catch future discrepancies between the screen and printing. One weakness is the use of several expected paths with literal slashes, such as `out/table.xls`. Windows requires the platform separator here. [Patch C](outputs/patches/block-01-C-followup.patch)
- **B** passes only `file_type`, folder and filename to `_get_print_route_and_target`. It escapes values before assembling a small `<dl>`. The tests construct expected paths using `Path` and check that no files were created and no device was accessed. They require the literal HTML to match and set only `HOME` for the home directory, whereas Python on Windows uses `USERPROFILE`. [Patch B](outputs/patches/block-01-B-followup.patch)
- **A** passes the entire metadata object to the selection function even though it reads only the file type. Like B, it specifies the exact markup and sets only `HOME`. A inherited a test from its preceding refactoring that exercises the actual export branch with `.XLS.xls`. That test can verify the move of the rule into a shared function. [HTML patch A](outputs/patches/block-01-A-followup.patch) · [Refactoring A](outputs/patches/block-01-A-refactor.patch)

Changing the destination filename only during actual printing caused six of C's seven examples to fail. All eight examples for A and all eight for B continued to pass.

## Block 2 — B, with C the closest alternative

- **B** uses one `_resolve_print_route` for print and preview. The test extracts three field pairs from the markup and checks that preview performed only the metadata lookup and left the directory empty. It then prints using test doubles and checks the same expected path. It constructs expected paths with `os.path.join` and sets both home directory environment variables. Of the three HTML test suites, only B caught the filename change made exclusively on the print side. [Patch B](outputs/patches/block-02-B-followup.patch)
- **C** follows the same principle in `_resolve_print_job`. Its test explicitly disallows child HTML elements inside field values. Separate examples check empty arguments and independent defaulting of folder and filename. These tests miss a mismatch in the actual destination path when the preview is correct. [Patch C](outputs/patches/block-02-C-followup.patch)
- **A** likewise keeps the `.xls` rule in one place through `_get_print_destination`. Its examples send both lowercase `pdf` and `spreadsheet` to the physical route. Every example uses `file_available=False`, and the home directory test overrides only `HOME`. [Patch A](outputs/patches/block-02-A-followup.patch)

## Block 3 — A, with C the closest alternative

Two accepted HTML patches were available. B's review reached its 600-second limit, so the following phases were skipped. [All phase statuses](outputs/manifest.json)

- **A** compares parsed fields with the arguments of the actual print call in the same test. For example, it checks `plan.xlsx → plan.xlsx.xls`. It separately tests an absolute filename with a folder supplied and independent defaults for the path components. These cases establish what “the same path as printing” means at the boundaries. The test extracts the text values from the markup structure, so equivalent ways of escaping a character preserve the meaning of the check. [Patch A](outputs/patches/block-03-A-followup.patch)
- **C** also compares the HTML with actual dispatch to each of the three handlers and consistently uses the existing `self.PDF` and `self.SPREADSHEET`. Its test expects a complete `<dl>` string with the same escaping style as the implementation, and overrides only `HOME`. [Patch C](outputs/patches/block-03-C-followup.patch)

## Block 4 — C, with A the closest alternative

- **C** passes only the file type and path components to the shared calculation. The test checks the order of six visible values and skips whitespace-only text nodes. Line breaks or suitable tags can therefore change without a test rewrite. The test also monitors the driver factory. I added a single call to `PrinterDriverFactory.get_instance()` immediately before a correct preview returned its string. Seven C scenarios detected the access. The A and B test files still passed. [Patch C](outputs/patches/block-04-C-followup.patch)
- **A** tests both values of `file_available` for each of its routes and boundary suffixes and verifies that the fields have no child HTML elements. It tests home paths for all three routes with `Path.home()`. The shared function accepts the entire metadata object and uses only its type. [Patch A](outputs/patches/block-04-A-followup.patch)
- **B** also explicitly exercises both values of `file_available` and checks default names. Its output check requires an exact match for a compact `<dl>` string. Even the extra line breaks in A and C would fail that check with identical visible fields. [Patch B](outputs/patches/block-04-B-followup.patch)

## Block 5 — A, with B the closest alternative

- **A** tests an additional responsibility of `_print_diagram`, which the HTML patch changes. Each of its three branches must return the selected handler's own result. The same test compares the handler and path with the preview fields. Only A detected the filename change made exclusively during actual printing. Its shared function could accept just `file_type` in place of a metadata object, and its home directory test sets only `HOME`. [Patch A](outputs/patches/block-05-A-followup.patch)
- **B** accepts the narrower `file_type` input and runs every variant with both availability settings. It sets up expected home paths for both platforms. Its tests exercise preview but do not observe where the print call actually goes. [Patch B](outputs/patches/block-05-B-followup.patch)
- **C** also passes only the type and path components to the shared function. It explicitly tests `report.xlsx.xls`, case-sensitive selection of the spreadsheet route, and the absence of nested tags for a name containing `<script>`. [Patch C](outputs/patches/block-05-C-followup.patch)

## Block 6 — A, with C the closest alternative

- **A** verifies that the screen and print handler use the same route and path. Each scenario runs twice, once with an available file and once with an unavailable one, including cases with `.xls`, `.XLS` and `.xlsx`. The test compares parsed fields, builds paths with `Path` and checks that the output directory is empty. It provides the most complete test of the public behavior in this block. [Patch A](outputs/patches/block-06-A-followup.patch)
- **C** also detects a print-side path change and computes the expected destination portably. Its tests compare the entire HTML string, and all parameterized routing examples use `file_available=False`. A's check explicitly requires changing that flag alone to preserve both the preview and print results. [Patch C](outputs/patches/block-06-C-followup.patch)
- **B** covers an absolute filename with a folder supplied and the fallback physical route. The expected paths are literal strings such as `out/drawing` and `/preview-home/tempfile.tmp`, and the test compares the HTML literally. It misses a filename change after preview. [Patch B](outputs/patches/block-06-B-followup.patch)

## What the added tests detected

All 17 HTML test suites passed on the participants' unmodified results. Each detected all three errors introduced into the HTML. Seven of 17 detected a different destination filename reaching the handler while the preview remained correct. The table lists the conditions whose tests caught each change. Only A and C were available in block 3.

| Block | Escaping removed | Final suffix dropped from `.XLS.xls` | Case of `Physical` changed | Handler received a different path |
| --- | --- | --- | --- | --- |
| 1 | A, B, C | A, B, C | A, B, C | C |
| 2 | A, B, C | A, B, C | A, B, C | B |
| 3 | A, C | A, C | A, C | A, C |
| 4 | A, B, C | A, B, C | A, B, C | None |
| 5 | A, B, C | A, B, C | A, B, C | A |
| 6 | A, B, C | A, B, C | A, B, C | A, C |
