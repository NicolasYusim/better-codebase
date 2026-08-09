import unittest
from decimal import Decimal

from src.pricing.customer_discount import customer_discount
from src.pricing.partner_rebate import partner_rebate


class PricingPolicyTest(unittest.TestCase):
    def test_customer_discount_uses_customer_cap(self):
        self.assertEqual(
            customer_discount(Decimal("1000.00"), 7), Decimal("75.00")
        )

    def test_partner_rebate_uses_partner_cap(self):
        self.assertEqual(
            partner_rebate(Decimal("10000.00"), 700), Decimal("500.00")
        )


if __name__ == "__main__":
    unittest.main()
