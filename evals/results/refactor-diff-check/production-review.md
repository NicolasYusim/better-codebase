# Where did the revised skill help in production code?

Three blinded reviewers preferred the revised skill in **5 of 12 pairs**, preferred the old skill in **2**, and judged **5 tied**. They reviewed the existing patches from the [shared-review experiment](README.md) after it ended. Each exercise contributes six runs on the same Python codebase. The result measures reviewer preference on those runs. It does not measure time saved on a subsequent change.

| Exercise | Revised preferred | Old preferred | Tie |
| --- | ---: | ---: | ---: |
| Supermarket Receipt | 3 | 1 | 2 |
| DiagramPrinter | 2 | 1 | 3 |
| **Total** | **5** | **2** | **5** |

## What the reviewers saw

Each reviewer worked in a separate model session. For each exercise they saw the original production file and six anonymous pairs of resulting files, reconstructed from the [accepted patches](data/runs.json). They considered how a maintainer would change a pricing rule or a printer operation. The test changes, implementers’ explanations, original rankings, and ordinary Sol arm were excluded. Within each exercise, each reviewer saw the revised version on the left three times and on the right three times, in randomized order.

Each pair has three votes, in reviewer order. **B** means old skill, **C** means revised skill, and **=** means tie. Two matching votes determine the outcome, including a tie. The ledger was checked against the three original responses and the recorded decoding. The original anonymous packets and decoding key are unavailable for a public replay.

| Pair | Receipt votes | Receipt outcome | Diagram votes | Diagram outcome |
| --- | --- | --- | --- | --- |
| 01 | `CCC` | Revised | `CCC` | Revised |
| 02 | `=C=` | Tie | `CCC` | Revised |
| 03 | `CCC` | Revised | `C==` | Tie |
| 04 | `===` | Tie | `===` | Tie |
| 05 | `BBB` | Old | `===` | Tie |
| 06 | `CCC` | Revised | `BBB` | Old |

## What a maintainer would edit

- **Receipt 03.** The [revised version](data/patches/receipt/block-03-C.patch) puts the five-item offer’s group count, threshold, remainder, and label in one branch. In the [old version](data/patches/receipt/block-03-B.patch), the first five-item check sets a divisor and a later check calculates the discount. All three preferred the revised version.
- **Receipt 05.** The [old version](data/patches/receipt/block-05-B.patch) uses `group_size` for the pair offer’s threshold, quotient, and remainder. The [revised version](data/patches/receipt/block-05-C.patch) uses the variable for the quotient but repeats the literal `2` in the threshold and remainder. All three preferred the old version. Both still spell out the pair size in the receipt label.
- **Diagram 01 and 06.** Reviewers unanimously preferred the version that returned early when a document could not start and kept printing, document closure, and conditional backup together. That version came from the [revised skill in 01](data/patches/diagram/block-01-C.patch) and the [old skill in 06](data/patches/diagram/block-06-B.patch). The other two versions extracted the admission check and left the nested print sequence in the caller ([01 old](data/patches/diagram/block-01-B.patch), [06 revised](data/patches/diagram/block-06-C.patch)).

The [primary rankings](data/summary.json) include test changes and ordinary Sol. They remain the source for either comparison with Sol. This retrospective used the same implementations and a different question, so its votes should be read separately.
