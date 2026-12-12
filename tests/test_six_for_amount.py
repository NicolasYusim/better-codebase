"""Test the new gate with disposable implementations, without an agent or third-party packages."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "evals/experiments/six-for-amount/gate.py"
FIXTURE = ROOT / "evals/cases/refactoring/supermarket-receipt/repo"


class SixItemGate(unittest.TestCase):
    def test_correct_price_wrong_remainder_and_lost_five(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / "checkout"
            shutil.copytree(FIXTURE, repo)

            def check(expected):
                outcome = subprocess.run([sys.executable, "-I", "-B", str(GATE)], cwd=repo, capture_output=True)
                self.assertEqual(outcome.returncode, expected, outcome.stderr)
                return outcome.stderr

            self.assertIn(b"SIX_FOR_AMOUNT", check(1))
            model = repo / "model_objects.py"
            model.write_text(model.read_text().replace("FIVE_FOR_AMOUNT = 4", "FIVE_FOR_AMOUNT = 4\n    SIX_FOR_AMOUNT = 5"))
            cart = repo / "shopping_cart.py"
            original = cart.read_text()
            branch = '''                if offer.offer_type == SpecialOfferType.SIX_FOR_AMOUNT and quantity >= 6:
                    amount = (quantity // 6) * (offer.argument - 6 * unit_price)
                    discount = Discount(p, f"6 for {offer.argument}", amount)
'''
            good = original.replace("                if discount:", branch + "                if discount:")
            cart.write_text(good)
            check(0)
            cart.write_text(good.replace("quantity // 6", "quantity / 6"))
            self.assertIn(b"quantity=7", check(1))
            cart.write_text(good.replace("quantity_as_int >= 5", "quantity_as_int >= 7"))
            self.assertIn(b"test_interleaved_distinct_prices", check(1))
