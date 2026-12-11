# How we validated DiagramPrinter

Before the first scored session on December 4, 2026, we froze the six A/B/C orderings, 102 input files, time limits and eligibility rule for the next phase. The original private protocol's SHA-256 is `f70c7bc62f8c7d7be8995d30184d23ac84c590284b26d3d857517c57c38ce6b2`. The published protocol keeps the frozen input hashes and omits the host environment. [Protocol](frozen-protocol.json) · [Patch comparison criteria](../../experiments/diagram-printer/comparison.md)

## Source project and isolation

All 16 files from the `python/` directory of the `with_tests` branch and the two root files containing the license and exercise instructions matched upstream byte for byte. The prepared source Git tree was `ef649e56a5349e503adb2370870c4d3aaa07384d`. The eight upstream tests passed with Python and pytest. The tests use printer test doubles. No physical device took part in the experiment. [Source provenance](../../cases/refactoring/diagram-printer/README.md) · [Upstream source](https://github.com/emilybache/DiagramPrinter-Refactoring-Kata/tree/3ac55fd8966b290989aa63c938fce0fa4260237d/python)

A preflight check found that importing ApprovalTests creates a directory alongside the tests. Participants in all three conditions could run pytest on a project copy in their writable temporary directory. Before freezing the protocol, we separately verified that the tests ran this way, that the source files, index and HEAD remained unchanged, and that a test write to a protected path failed. The neutral preflight session used Sol with medium reasoning effort and was excluded from the 18 experimental runs. [Shared participant instructions](../../experiments/diagram-printer/prompts/common.md) · [Experiment adapter](../../experiments/diagram-printer/run.py)

## Acceptance checks

For each submitted patch the runner starts three independent processes on separate copies of the tree. The first runs the upstream tests, the second runs all project tests including the participant's tests, and the third runs the organizer's external checks. A separate check verifies the integrity of protected files. Patches may change `diagram_printer.py` and `physical_printer.py` and add new files. The upstream tests and external components stay unchanged. [Independent checks](../../experiments/diagram-printer/checks.py) · [Validator tests](../../../tests/test_diagram_checks.py)

- **Routing.** The checks verify metadata forwarding, exporter or device selection, exact paths and the return value seen by the caller. Spreadsheet cases cover the case-sensitive `.xls` extension rule.
- **Physical printing.** The checks record the order of device and queue calls for an unavailable printer, insufficient toner, a negative job count, a document that fails to start and a driver failure. On success they check document closure, conditional backup and driver release.
- **HTML.** The checks verify the route, source path and destination path in the visible text. Cases include special characters, an unknown type, `None`, default paths and suffixes in different cases. Test doubles record calls to components that could start printing or exporting. Participants chose their own markup. [Full task](../../experiments/diagram-printer/prompts/followup.md)

## Interpreting the assessments

Conditions A, B and C identify the workflow during review and refactoring. In every condition a new session wrote the HTML from identical instructions, starting with the accepted refactoring. The independent grader had 300 seconds to assess the review and the refactoring. Validation required quotes to match the response exactly and source snippets to match the files. The reference set covers two mechanisms identified in advance. The grader could also record additional supported findings. [Reference criteria](../../cases/refactoring/diagram-printer/oracle.json) · [Grading rubric](../../experiments/diagram-printer/prompts/grader.md)

The separate choice of patches to keep in the project was based on code and tests, with condition labels visible. For an HTML patch to pass on the original kata, it had to apply unchanged, pass the same acceptance checks and produce the same sample preview. This check identifies which preceding changes the completed patch needs. It does not measure the effort it would take to write the feature from scratch.

## Replay and release verification

The runner verified all 54 scheduled records. A separate replay reapplied 34 nonempty patches, verified the starting and ending trees, and reproduced the acceptance results. We then applied each of the 17 HTML patches separately to the original kata. The gallery contains the 17 complete preview strings and their patches. An offline Chromium check opened 18 pages and resolved all 69 local links. [Gallery](outputs/index.html) · [Patch replay](replay-summary.json) · [HTML patches on the original kata](html-on-baseline.json)

The repository check and `python3 evals/harness.py fixtures` passed. The standard `python3 -m unittest discover -s tests -v` command discovered 88 tests and skipped two. With the installed TypeScript, Ruby and Vibe integrations enabled, the extended configuration ran all 92 tests. The local link checker skips the private capture directory `.local-evals/`, where isolated copies of upstream READMEs link beyond their snapshots. A separate test verifies that the checker still catches a broken link in a published report. [Repository checker](../../../scripts/check_repo.py) · [Link validation test](../../../tests/test_repository.py)

For all 52 participant sessions that started, the host confirmed `gpt-6.2-sol` and `medium` reasoning effort. There were 51 completed responses. Only partial usage data was available for B's interrupted review. The model revision and dollar cost remain unknown. Each of the 17 grading attempts is recorded separately from acceptance. The local index records SHA-256 hashes for the original captures. The de-identified material contains the findings from all 15 validated assessments. [Phase log](data/report.md) · [Artifact index](data/raw-index.json) · [Grader decisions](adjudications.json)
