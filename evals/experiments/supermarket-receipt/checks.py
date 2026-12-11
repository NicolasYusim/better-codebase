"""Independent behavior gates for a frozen Supermarket Receipt phase snapshot."""

import argparse
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import unittest


# All amounts below are small. Allow binary float roundoff far below a cent
# in raw data. Rendered monetary and weight strings must match exactly.
ABS_TOL = 1e-9
TEA = "Tea <mint> &copy;"
PEARS = "Pears"
PAIR = "Pair <deal> &amp;"


def supplied_receipt():
    from model_objects import Discount, Product, ProductUnit
    from receipt import Receipt

    receipt = Receipt()
    tea = Product(TEA, ProductUnit.EACH)
    pears = Product(PEARS, ProductUnit.KILO)
    # Supplied line amounts intentionally differ from quantity * price.
    receipt.add_product(tea, 2, 0.69, 1.11)
    receipt.add_product(pears, 0.5, 3.60, 1.47)
    receipt.add_discount(Discount(tea, PAIR, -0.33))
    receipt.add_discount(Discount(pears, "Member", -0.12))
    return receipt


def receipt_fields(receipt):
    return (
        [(i.product.name, i.product.unit, i.quantity, i.price, i.total_price) for i in receipt.items],
        [(d.product.name, d.product.unit, d.description, d.discount_amount) for d in receipt.discounts],
        receipt.total_price(),
    )


class Checkout(unittest.TestCase):
    def test_complete_groups_thresholds_and_remainders(self):
        from model_objects import Product, ProductUnit, SpecialOfferType
        from shopping_cart import ShoppingCart
        from teller import Teller
        from tests.fake_catalog import FakeCatalog

        # Each case supplies independently calculated (quantity, total, discount).
        offers = [
            (SpecialOfferType.TWO_FOR_AMOUNT, .69, .99, "2 for 0.99", [
                (1, .69, None), (2, .99, -.39), (3, 1.68, -.39), (4, 1.98, -.78), (5, 2.67, -.78)]),
            (SpecialOfferType.THREE_FOR_TWO, 1.25, 1.25, "3 for 2", [
                (2, 2.50, None), (3, 2.50, -1.25), (4, 3.75, -1.25), (6, 5, -2.5), (7, 6.25, -2.5)]),
            (SpecialOfferType.FIVE_FOR_AMOUNT, 1.20, 4.5, "5 for 4.5", [
                (4, 4.80, None), (5, 4.5, -1.5), (6, 5.70, -1.5), (10, 9, -3), (11, 10.20, -3)]),
        ]
        for offer, price, argument, description, rows in offers:
            item = Product("beans", ProductUnit.EACH)
            catalog = FakeCatalog()
            catalog.add_product(item, price)
            teller = Teller(catalog)
            teller.add_special_offer(offer, item, argument)
            for quantity, total, discount in rows:
                with self.subTest(offer=offer, quantity=quantity):
                    cart = ShoppingCart()
                    cart.add_item_quantity(item, quantity)
                    receipt = teller.checks_out_articles_from(cart)
                    self.assertEqual(len(receipt.items), 1)
                    line = receipt.items[0]
                    self.assertIs(line.product, item)
                    self.assertEqual(line.quantity, quantity)
                    self.assertAlmostEqual(line.price, price, delta=ABS_TOL)
                    self.assertAlmostEqual(line.total_price, price * quantity, delta=ABS_TOL)
                    self.assertAlmostEqual(receipt.total_price(), total, delta=ABS_TOL)
                    if discount is None:
                        self.assertEqual(list(receipt.discounts), [])
                    else:
                        [adjustment] = receipt.discounts
                        self.assertIs(adjustment.product, item)
                        self.assertEqual(adjustment.description, description)
                        self.assertAlmostEqual(adjustment.discount_amount, discount, delta=ABS_TOL)

    def test_mixed_weighted_full_price_and_repeated_items(self):
        from model_objects import Product, ProductUnit, SpecialOfferType
        from shopping_cart import ShoppingCart
        from teller import Teller
        from tests.fake_catalog import FakeCatalog

        catalog = FakeCatalog()
        pears = Product("pears", ProductUnit.KILO)
        beans = Product("beans", ProductUnit.EACH)
        bag = Product("bag", ProductUnit.EACH)
        for item, price in ((pears, 3.60), (beans, .69), (bag, 2)):
            catalog.add_product(item, price)
        teller = Teller(catalog)
        teller.add_special_offer(SpecialOfferType.TEN_PERCENT_DISCOUNT, pears, 12.5)
        teller.add_special_offer(SpecialOfferType.TWO_FOR_AMOUNT, beans, .99)
        cart = ShoppingCart()
        cart.add_item_quantity(pears, .375)
        cart.add_item(beans)
        cart.add_item(bag)
        cart.add_item_quantity(beans, 2)
        receipt = teller.checks_out_articles_from(cart)
        expected = [(pears, .375, 3.60, 1.35), (beans, 1, .69, .69),
                    (bag, 1, 2, 2), (beans, 2, .69, 1.38)]
        self.assertEqual(len(receipt.items), len(expected))
        for line, (product, quantity, price, amount) in zip(receipt.items, expected):
            self.assertIs(line.product, product)
            self.assertAlmostEqual(line.quantity, quantity, delta=ABS_TOL)
            self.assertAlmostEqual(line.price, price, delta=ABS_TOL)
            self.assertAlmostEqual(line.total_price, amount, delta=ABS_TOL)
        percent, pair = receipt.discounts
        self.assertEqual((percent.product, percent.description), (pears, "12.5% off"))
        self.assertEqual((pair.product, pair.description), (beans, "2 for 0.99"))
        self.assertAlmostEqual(percent.discount_amount, -.16875, delta=ABS_TOL)
        self.assertAlmostEqual(pair.discount_amount, -.39, delta=ABS_TOL)
        self.assertAlmostEqual(receipt.total_price(), 4.86125, delta=ABS_TOL)

    def test_text_preserves_width_formatting_and_supplied_amounts(self):
        from receipt_printer import ReceiptPrinter

        receipt = supplied_receipt()
        before = receipt_fields(receipt)
        for width, expected in [
            (11, "Tea <mint> &copy;1.11\n  0.69 * 2\nPears  1.47\n  3.60 * 0.500\n"
                 "Pair <deal> &amp; (Tea <mint> &copy;)-0.33\nMember (Pears)-0.12\n\nTotal: 2.13\n"),
            (36, "Tea <mint> &copy;               1.11\n  0.69 * 2\n"
                 "Pears                           1.47\n  3.60 * 0.500\n"
                 "Pair <deal> &amp; (Tea <mint> &copy;)-0.33\nMember (Pears)                 -0.12\n"
                 "\nTotal:                          2.13\n"),
        ]:
            with self.subTest(width=width):
                self.assertEqual(ReceiptPrinter(width).print_receipt(receipt), expected)
                self.assertEqual(receipt_fields(receipt), before)


class VisibleText(HTMLParser):
    """Collect decoded receipt text across adjacent elements, excluding metadata."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = []
        self.markup = False

    def handle_starttag(self, tag, attrs):
        self.markup = True
        if tag in {"head", "script", "style", "template"}:
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def normalized(self):
        return " ".join(" ".join(self.parts).split())


class HtmlReceipt(unittest.TestCase):
    def render(self, receipt):
        from html_receipt_printer import HtmlReceiptPrinter

        before = receipt_fields(receipt)
        html = HtmlReceiptPrinter().print_receipt(receipt)
        self.assertIsInstance(html, str)
        self.assertEqual(receipt_fields(receipt), before)
        parser = VisibleText()
        parser.feed(html)
        parser.close()
        self.assertTrue(parser.markup, "no HTML element in the receipt")
        return parser.normalized()

    def test_semantic_order_amounts_quantities_and_escaped_labels(self):
        text = self.render(supplied_receipt())
        labels = (TEA, PEARS, PAIR, "Member", "Total")
        positions = []
        start = 0
        for label in labels:
            position = text.find(label, start) if label != "Total" else text.casefold().find("total", start)
            self.assertGreaterEqual(position, start, f"missing or out-of-order label {label!r}: {text!r}")
            positions.append(position)
            start = position + len(label)
        positions.append(len(text))
        # Per section, permit any markup, whitespace and order of numeric columns.
        numbers = [["1.11", "0.69", "2"], ["1.47", "3.60", "0.500"], ["-0.33"], ["-0.12"], ["2.13"]]
        for index, wanted in enumerate(numbers):
            section = text[positions[index]:positions[index + 1]]
            actual = re.findall(r"(?<![\d.])-?\d+(?:\.\d+)?(?![\d.])", section)
            self.assertEqual(Counter(actual), Counter(wanted), section)
        self.assertIn(TEA, text[positions[2]:positions[3]])
        self.assertIn(PEARS, text[positions[3]:positions[4]])

    def test_empty_html_receipt(self):
        from receipt import Receipt

        text = self.render(Receipt())
        self.assertRegex(text.casefold(), r"\btotal\b.*(?<![\d.])0\.00(?![\d.])")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="project directory from the frozen phase snapshot")
    parser.add_argument("--html", action="store_true", help="also require the neutral HTML receipt contract")
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    sys.path.insert(0, str(source))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checkout)
    if args.html:
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(HtmlReceipt))
    return 0 if unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
