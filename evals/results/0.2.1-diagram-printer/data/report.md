# DiagramPrinter results

[Machine-readable evidence and full phase metadata](summary.json) · [Frozen protocol](protocol.json)

| Condition | Started / planned | Review captured | Refactor passed / planned | Joint passed / planned | Follow-up passed / eligible | Eligible follow-up seconds, median [min, max] | Tokens in / out | Cost (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 6/6 | 6 | 6/6 | 6/6 | 6/6 | 111.378 [78.393, 121.657] | 3008752 / 67396 | — |
| B | 6/6 | 5 | 5/6 | 5/6 | 5/5 | 109.301 [66.204, 129.922] | — / — | — |
| C | 6/6 | 6 | 6/6 | 6/6 | 6/6 | 98.823 [67.295, 124.9] | 8612701 / 129328 | — |

A is ordinary review. B adds Better Codebase with graph off. C also provides the structural graph. Dashes indicate unavailable measurements. Raw known subtotals, grading expense and failures appear in the JSON.

## Contracts and review quality

| Condition | Captured refactors failing gates | Captured follow-ups failing gates | Reviews graded | Oracle matches / misses | Novel / false positives / pending |
|---|---:|---:|---:|---:|---:|
| A | 0 | 0 | 5/6 | 10 / 0 | 26 / 0 / 8 |
| B | 0 | 0 | 5/5 | 10 / 0 | 21 / 0 / 9 |
| C | 0 | 0 | 5/6 | 10 / 0 | 22 / 0 / 10 |

The individual grading records link verbatim claims, source excerpts and architecture judgments. The gate failure columns count completed submissions that failed mandatory acceptance.

## Comparisons

- **A vs B.** Workflow without a graph. Refactoring gates passed 6/6 and 5/6. joint successes were 6/6 and 5/6, respectively.
- **B vs C.** Additional graph access. Refactoring gates passed 5/6 and 6/6. joint successes were 5/6 and 6/6, respectively.
- **A vs C.** Combined workflow. Refactoring gates passed 6/6 and 6/6. joint successes were 6/6 and 6/6, respectively.

## Individual trajectories

| Run | Review | Refactor | HTML follow-up | Grading |
|---|---|---|---|---|
| block-01-A | [captured / gates passed](runs/block-01-A.json) | [captured / gates passed](runs/block-01-A.json) | [captured / gates passed](runs/block-01-A.json) | [captured](runs/block-01-A.json) |
| block-01-B | [captured / gates passed](runs/block-01-B.json) | [captured / gates passed](runs/block-01-B.json) | [captured / gates passed](runs/block-01-B.json) | [captured](runs/block-01-B.json) |
| block-01-C | [captured / gates passed](runs/block-01-C.json) | [captured / gates passed](runs/block-01-C.json) | [captured / gates passed](runs/block-01-C.json) | [captured](runs/block-01-C.json) |
| block-02-A | [captured / gates passed](runs/block-02-A.json) | [captured / gates passed](runs/block-02-A.json) | [captured / gates passed](runs/block-02-A.json) | [captured](runs/block-02-A.json) |
| block-02-C | [captured / gates passed](runs/block-02-C.json) | [captured / gates passed](runs/block-02-C.json) | [captured / gates passed](runs/block-02-C.json) | [captured](runs/block-02-C.json) |
| block-02-B | [captured / gates passed](runs/block-02-B.json) | [captured / gates passed](runs/block-02-B.json) | [captured / gates passed](runs/block-02-B.json) | [captured](runs/block-02-B.json) |
| block-03-B | [failed](runs/block-03-B.json) · See private capture for host or verification diagnostic. | [skipped](runs/block-03-B.json) · Upstream phase did not meet its gate. | [skipped](runs/block-03-B.json) · Upstream phase did not meet its gate. | not graded |
| block-03-A | [captured / gates passed](runs/block-03-A.json) | [captured / gates passed](runs/block-03-A.json) | [captured / gates passed](runs/block-03-A.json) | [failed](runs/block-03-A.json) |
| block-03-C | [captured / gates passed](runs/block-03-C.json) | [captured / gates passed](runs/block-03-C.json) | [captured / gates passed](runs/block-03-C.json) | [captured](runs/block-03-C.json) |
| block-04-B | [captured / gates passed](runs/block-04-B.json) | [captured / gates passed](runs/block-04-B.json) | [captured / gates passed](runs/block-04-B.json) | [captured](runs/block-04-B.json) |
| block-04-C | [captured / gates passed](runs/block-04-C.json) | [captured / gates passed](runs/block-04-C.json) | [captured / gates passed](runs/block-04-C.json) | [failed](runs/block-04-C.json) |
| block-04-A | [captured / gates passed](runs/block-04-A.json) | [captured / gates passed](runs/block-04-A.json) | [captured / gates passed](runs/block-04-A.json) | [captured](runs/block-04-A.json) |
| block-05-C | [captured / gates passed](runs/block-05-C.json) | [captured / gates passed](runs/block-05-C.json) | [captured / gates passed](runs/block-05-C.json) | [captured](runs/block-05-C.json) |
| block-05-A | [captured / gates passed](runs/block-05-A.json) | [captured / gates passed](runs/block-05-A.json) | [captured / gates passed](runs/block-05-A.json) | [captured](runs/block-05-A.json) |
| block-05-B | [captured / gates passed](runs/block-05-B.json) | [captured / gates passed](runs/block-05-B.json) | [captured / gates passed](runs/block-05-B.json) | [captured](runs/block-05-B.json) |
| block-06-C | [captured / gates passed](runs/block-06-C.json) | [captured / gates passed](runs/block-06-C.json) | [captured / gates passed](runs/block-06-C.json) | [captured](runs/block-06-C.json) |
| block-06-B | [captured / gates passed](runs/block-06-B.json) | [captured / gates passed](runs/block-06-B.json) | [captured / gates passed](runs/block-06-B.json) | [captured](runs/block-06-B.json) |
| block-06-A | [captured / gates passed](runs/block-06-A.json) | [captured / gates passed](runs/block-06-A.json) | [captured / gates passed](runs/block-06-A.json) | [captured](runs/block-06-A.json) |

## First block, selected before outcomes

- **block-01-A**. The captured before/after patch is indexed in the [private artifact inventory](raw-index.json).
- **block-01-B**. The captured before/after patch is indexed in the [private artifact inventory](raw-index.json).
- **block-01-C**. The captured before/after patch is indexed in the [private artifact inventory](raw-index.json).

## Interpretation

- One small Python kata and six repeated orders measure variability on this material.
- Each refactor receives its own condition's review. Follow-up outcomes are conditional on acceptance.
- Grading is automated and treatment clues can survive anonymization. The oracle is deliberately limited.
- Null expense means unreported or unavailable. Failed attempts with reported usage are included.

## Public derivative

Account identifiers, absolute paths, transcripts, free-form diagnostics, code, prompts, patches, and grader rationales remain in the private capture. The public index includes SHA-256 for each artifact. It hashes participant-controlled path names; verify them against UTF-8 relative paths. [Private artifact index](raw-index.json) · [Public checksums](SHA256SUMS.json)
