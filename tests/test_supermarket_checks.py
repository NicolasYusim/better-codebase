"""Exercise the experiment's independent gates on disposable snapshots."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "evals/experiments/supermarket-receipt/checks.py"
FIXTURE = ROOT / "evals/cases/refactoring/supermarket-receipt/repo"
# Static parser specimens, used only to test the grading infrastructure.
TEA = "Tea &lt;mint&gt; &amp;copy;"
PEARS = "Pears"
TEA_LINE = f"<dt>{TEA}</dt><dd>0.69 × 2</dd><dd>1.11</dd>"
PEARS_LINE = f"<dt>{PEARS}</dt><dd>3.60 × 0.500</dd><dd>1.47</dd>"
PAIR_LINE = f"<dt>Pair &lt;deal&gt; &amp;amp; ({TEA})</dt><dd>-0.33</dd>"
MEMBER_LINE = f"<dt>Member ({PEARS})</dt><dd>-0.12</dd>"
BODY = f"<dl>{TEA_LINE}{PEARS_LINE}{PAIR_LINE}{MEMBER_LINE}<dt>Total</dt><dd>2.13</dd></dl>"


class SupermarketChecksTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "copy"
        shutil.copytree(FIXTURE, self.source)

    def check(self, expected, *args):
        result = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(CHECKS), str(self.source), *args],
                                capture_output=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout

    def test_baseline_passes_but_upstream_group_remainder_fails(self):
        self.check(0)
        file = self.source / "shopping_cart.py"
        file.write_text(file.read_text().replace("quantity_as_int // x", "quantity_as_int / x"))
        self.assertIn("quantity=3", self.check(1))

    def test_text_recalculation_fails_even_if_all_other_fields_match(self):
        file = self.source / "receipt_printer.py"
        file.write_text(file.read_text().replace("self.print_price(item.total_price)",
                                                "self.print_price(item.price * item.quantity)"))
        self.assertIn("test_text_preserves_width", self.check(1))

    def html_specimen(self, body, mutation=""):
        (self.source / "html_receipt_printer.py").write_text(
            "class HtmlReceiptPrinter:\n"
            "    def print_receipt(self, receipt):\n"
            "        if not receipt.items:\n"
            "            return '<p>Total <b>0.00</b></p>'\n"
            + mutation + "        return " + repr(body) + "\n",
            encoding="utf-8",
        )

    def test_html_allows_semantic_markup_and_rejects_wrong_values_and_order(self):
        self.html_specimen(BODY)
        self.check(0, "--html")
        for label, mutant in [
            ("unescaped product", BODY.replace(TEA, "Tea <mint> &copy;")),
            ("unescaped discount", BODY.replace("&lt;deal&gt;", "<deal>")),
            ("wrong line total", BODY.replace("1.11", "1.38")),
            ("wrong raw weight format", BODY.replace("0.500", "0.5")),
            ("wrong item order", BODY.replace(TEA_LINE + PEARS_LINE, PEARS_LINE + TEA_LINE)),
            ("wrong discount order", BODY.replace(PAIR_LINE + MEMBER_LINE, MEMBER_LINE + PAIR_LINE)),
            ("extra charge", BODY.replace("2.13</dd>", "2.13 and surcharge 1.99</dd>")),
        ]:
            with self.subTest(label=label):
                self.html_specimen(mutant)
                self.assertIn("FAIL: test_semantic_order", self.check(1, "--html"))

    def test_renderer_must_leave_receipt_fields_unchanged(self):
        self.html_specimen(BODY, "        receipt.items[0].total_price = 9.99\n")
        self.assertIn("FAIL: test_semantic_order", self.check(1, "--html"))


if __name__ == "__main__":
    unittest.main()
