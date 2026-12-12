"""Check the new rule independently through the public checkout API."""
from pathlib import Path
import sys
import unittest


class SixForAmount(unittest.TestCase):
    def setUp(self):
        from model_objects import Product, ProductUnit, SpecialOfferType
        from teller import Teller
        from tests.fake_catalog import FakeCatalog

        catalog = FakeCatalog()
        self.teller = Teller(catalog)
        self.six = Product("coffee", ProductUnit.EACH)
        self.five = Product("tea", ProductUnit.EACH)
        catalog.add_product(self.six, 2.0)
        catalog.add_product(self.five, 1.2)
        self.teller.add_special_offer(SpecialOfferType.SIX_FOR_AMOUNT, self.six, 7.5)
        self.teller.add_special_offer(SpecialOfferType.FIVE_FOR_AMOUNT, self.five, 4.5)

    def checkout(self, *scans):
        from shopping_cart import ShoppingCart

        cart = ShoppingCart()
        for product, count in scans:
            cart.add_item_quantity(product, count)
        return self.teller.checks_out_articles_from(cart)

    def test_group_and_leftovers(self):
        for quantity, total, amount in [(5, 10, None), (6, 7.5, -4.5), (7, 9.5, -4.5),
                                        (12, 15, -9), (14, 19, -9)]:
            with self.subTest(quantity=quantity):
                receipt = self.checkout((self.six, quantity))
                self.assertAlmostEqual(receipt.total_price(), total)
                self.assertEqual([(d.product, d.description, d.discount_amount) for d in receipt.discounts],
                                 [] if amount is None else [(self.six, "6 for 7.5", amount)])

    def test_interleaved_distinct_prices(self):
        from model_objects import SpecialOfferType

        self.teller.add_special_offer(SpecialOfferType.SIX_FOR_AMOUNT, self.six, 8.25)
        receipt = self.checkout((self.six, 4), (self.five, 6), (self.six, 3))
        self.assertAlmostEqual(receipt.total_price(), 15.95)
        first, second = receipt.discounts
        self.assertEqual((first.product, first.description), (self.six, "6 for 8.25"))
        self.assertAlmostEqual(first.discount_amount, -3.75)
        self.assertEqual((second.product, second.description), (self.five, "5 for 4.5"))
        self.assertAlmostEqual(second.discount_amount, -1.5)


if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))
    unittest.main(verbosity=2)
