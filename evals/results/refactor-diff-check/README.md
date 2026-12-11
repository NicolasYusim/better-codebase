# Does checking the finished diff lead to a better refactor?

**Given the same review and with the graph disabled, the revised Better Codebase skill (C) ranked above the old skill (B) in 6 blind comparisons and below it in 5.** C led 4–1 on Supermarket Receipt. B led 4–2 on DiagramPrinter. Judges returned 11 valid ballots out of 12 planned. All 36 refactors passed independent acceptance checks. The overall result was close, and the two exercises favored different versions. [Rankings](data/summary.json) · [What participants received](delivery.md)

One paragraph changed in the implementation instructions. It asks the implementer to use the finished diff to identify which parts of the code would need editing for the same rule change before and after the refactor. Ordinary Sol (A), the old Better Codebase skill (B), and the revised skill (C) all received the same review and source files for each exercise, with 10 minutes to implement a refactor. Session logs show that the new paragraph appeared in tool output in all 12 C sessions. Judges received only anonymous materials for comparing code and tests. [Revised instructions](../../../skills/better-codebase/references/safe-implementation.md) · [Method](method.md)

In the control comparison, judges who saw the code and tests ranked the revised skill above ordinary Sol in **7 of 11** evaluated pairs. Each took first place four times in the three-way rankings. In a separate blind comparison, three reviewers saw only the production code from the old and revised skills. Across 12 pairs, they preferred the revised skill in **5**, preferred the old skill in **2**, and judged **5** tied. In Supermarket Receipt block 3, for example, all three preferred the revised skill because they could check one offer’s threshold, calculation, and label in a single branch. [Votes and code examples](production-review.md) · [Exercise sources and licenses](../../../THIRD_PARTY_NOTICES.md)

## Three pairwise comparisons

The first number in each pairwise column counts wins for the first condition named. For example, 7–4 means that C ranked above A seven times. A pairwise comparison uses both candidates’ ranks even when the third candidate wins the block.

| Exercise | C vs. B | C vs. A | B vs. A | First places A / B / C | Valid ballots |
| --- | ---: | ---: | ---: | ---: | ---: |
| Supermarket Receipt | 4–1 | 2–3 | 1–4 | 3 / 0 / 2 | 5/6 |
| DiagramPrinter | 2–4 | 5–1 | 5–1 | 1 / 3 / 2 | 6/6 |
| **Both** | **6–5** | **7–4** | **6–5** | **4 / 3 / 4** | **11/12** |

The judges could award ties. Every valid primary ballot ranked all three candidates without a tie. The old skill won more often on physical printing, and the revised skill won more often on discount rules. Ordinary Sol and the revised skill each took four first places. C versus B is the comparison that tests the added paragraph. Counting both skill versions as one team would give that team two chances at first place in each block. [Exact ranks and all three pairwise outcomes](data/summary.json)

## What the judges chose blind

The condition letters below were revealed after the primary ballots were sealed. Each cell lists the judge’s preferences from first to last. The linked ballots give the judge’s reasoning under the original aliases and include verified quotations from the code.

| Block | Supermarket Receipt | DiagramPrinter |
| --- | --- | --- |
| 1 | **A › C › B.** A and C put the calculation and label for the “five for a fixed amount” offer in one branch. A makes the difference between the regular and offer prices easier to trace. [Ballot](data/ballots/receipt/01.json) | **C › B › A.** C extracted the steps that run once a print job is accepted. Its tests distinguish a false print result from a driver exception. [Ballot](data/ballots/diagram/01.json) |
| 2 | **A › C › B.** A keeps an offer’s parameters together and tests quantities just below the threshold. C adds a check for discount order and rounding on a printed receipt with mixed offers. [Ballot](data/ballots/receipt/02.json) | **C › B › A.** C makes it clear that the document closes before the backup is written, which metadata object is passed, and which exact path is used. B tests the reasons for rejecting a job thoroughly. [Ballot](data/ballots/diagram/02.json) |
| 3 | **C › A › B.** C keeps an offer’s condition, remainder calculation, and label together. Its tests cover fractional quantities spanning multiple groups and quantities below the threshold. [Ballot](data/ballots/receipt/03.json) | **B › C › A.** B checks that physical printing still reports success when there is no file to back up and that a driver exception reaches the caller. [Ballot](data/ballots/diagram/03.json) |
| 4 | **C › B › A.** C and B have similar offer code. C’s tests for multiple complete groups and a printed receipt with mixed offers gave it the edge. [Ballot](data/ballots/receipt/04.json) | **A › B › C.** A tests what happens with and without a backup file and where the call sequence stops on an exception. C’s tests focus on job admission and on what happens if the document cannot start. [Ballot](data/ballots/diagram/04.json) |
| 5 | **A › B › C.** A makes the offer terms easier to change. B takes the group size from one variable. C repeats the literal 5 in the threshold check and the remainder calculation. [Ballot](data/ballots/receipt/05.json) | **B › C › A.** B’s sparse toner map catches an unnecessary read of the next color after a job is rejected. C’s complete map allows the extra read. [Ballot](data/ballots/diagram/05.json) |
| 6 | **Primary ballot missing. Supplemental ranking C › A › B.** C keeps an offer’s threshold, calculation, remainder, and label together. A future change in B would touch separate parts of the code. [Primary record](data/ballots/receipt/06.json) · [Supplemental ballot](supplemental-receipt-06/ballot.json) | **B › C › A.** B checks that an open document closes after an unsuccessful print and verifies the order of backup and driver release. C’s new tests focus on job admission. [Ballot](data/ballots/diagram/06.json) |

## Supplemental judging for Supermarket Receipt block 6

On the first judging attempt, the service reported insufficient capacity for the selected model. Under the prespecified protocol, the primary result for the block remained missing. After the primary rankings were revealed, a separate blind session was arranged for these three candidates. Before that session, the organizers recorded the hashes of the original packet, the rubric, the new anonymous packet, and the new key. All three aliases changed. The judge saw the same materials in a different order. The session used the same Sol model at medium reasoning effort, time limit, and evidence checks. [Supplemental comparison design](supplemental-receipt-06/design.json) · [Seal](supplemental-receipt-06/seal.json) · [Decoded result](supplemental-receipt-06/result.json)

The judge ranked the candidates **C › A › B**. C repeats the group size within one branch. B sets the value earlier, but the threshold and remainder still use separate literals. A uses one group size for both the threshold and the remainder. The judge favored C because the whole rule sits in one place and its tests directly check each discount amount when scans alternate. Filling the single missing ballot with this supplemental judgment would put C ahead of B **5–1** on Supermarket Receipt and **7–5** overall. The prespecified analysis remains **6–5 with one missing ballot**. [Judgment and code quotations](supplemental-receipt-06/ballot.json) · [Exact C patch](data/patches/receipt/block-06-C.patch) · [Exact B patch](data/patches/receipt/block-06-B.patch)

## Two differences you can check in the code

- **In C’s favor, Supermarket Receipt block 4.** Reversing the order in which the text printer iterated over discounts left the receipt model’s list of discounts unchanged. The tests from C and A caught the wrong order on the printed receipt. All 20 tests from B still passed. C’s test protects the result the customer sees. [C patch](data/patches/receipt/block-04-C.patch) · [B patch](data/patches/receipt/block-04-B.patch)
- **In B’s favor, DiagramPrinter block 6.** Closing an open document only when printing succeeds means the device never receives `end_document` after the driver returns false. One of B’s 16 tests failed. All 11 tests from C and all eight from A passed with the bug in place. This gives a concrete reason to prefer the old skill in this block. [B patch](data/patches/diagram/block-06-B.patch) · [C patch](data/patches/diagram/block-06-C.patch)

These changes were made on disposable copies after the ballots were sealed. They help explain two of the rankings. Each of the 36 original patches was reapplied to the starting kata, its resulting Git tree was verified, and all three sets of checks were rerun. [Patches and acceptance results](data/runs.json) · [Local replay command](../../experiments/refactor-diff-check/README.md)

## What the results say about the added paragraph

On the discount exercise, there are examples where the revised skill brings the parts of a rule together and better protects observable behavior. On the printer exercise, the old skill more often produced tests that caught errors in the order of device operations. C’s narrow lead on the primary ballots, with the two exercises favoring different versions, gives limited reason to expect the paragraph to help on other tasks. The logs confirm that the instruction reached the implementers. An individual patch cannot establish which decisions it caused. [Instruction delivery audit](delivery.md) · [Study limitations](method.md)
