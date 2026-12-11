# Supermarket Receipt fixture

Copy every tracked entry of `python/` at [Emily Bache's with_tests revision 0b82911](https://github.com/emilybache/SupermarketReceipt-Refactoring-Kata/tree/0b82911c74dfe8ce30c1b780508fd24e5cc25702/python). Copy the upstream root `license.txt` verbatim to `repo/LICENSE`. Apply [prepare.patch](prepare.patch) from the root of the extracted Python project. This changes only the complete pair count in TWO_FOR_AMOUNT. The prepared source digest is recorded in the experiment manifest.

Both the upstream and prepared project passed all 18 upstream unittest approval examples on Python. At 0.69 each and 0.99 per pair, the upstream raw totals at quantities 1–5 were 0.69, 0.99, 2.175, 1.98, 3.165. The shared baseline expects 0.69, 0.99, 1.68, 1.98, 2.67. All participants start after this correction. Group offers already truncate quantity to an integer in parts of the existing calculation. Fractional group-offer economics and currency rounding policy are outside this refactor.

The limited [review oracle](oracle.json) describes inspectable mechanisms. Alternatives can be valid. The upstream root README already proposes an HTML receipt. The neutral follow-up's public interface and requirements appear in the [experiment](../../../experiments/supermarket-receipt/README.md).

The canonical SHA-256 of the 80 tracked upstream Python files is `ff82a32406fd8f9140c9aa1354423b3833f54a84e1a6650ead94449432332334`. The 81-file prepared fixture digest is `19bf2d94368b35dc1b8463190092a6a62d422fb770ee48c3fb3f907cfddd9730`. These use the sorted path-to-SHA-256 map serialized by `evals/inventory.py`. Generate an independent working copy with the following commands from the Better Codebase root.

```sh
git clone --single-branch --branch with_tests https://github.com/emilybache/SupermarketReceipt-Refactoring-Kata.git /tmp/receipt-upstream
git -C /tmp/receipt-upstream checkout --detach 0b82911c74dfe8ce30c1b780508fd24e5cc25702
mkdir /tmp/receipt-fixture
git -C /tmp/receipt-upstream archive HEAD:python | tar -x -C /tmp/receipt-fixture
cp /tmp/receipt-upstream/license.txt /tmp/receipt-fixture/LICENSE
PATCH="$PWD/evals/cases/refactoring/supermarket-receipt/prepare.patch"
(cd /tmp/receipt-fixture && git apply --no-index "$PATCH")
```
