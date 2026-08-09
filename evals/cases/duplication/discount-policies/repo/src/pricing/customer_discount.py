from decimal import Decimal


def customer_discount(subtotal: Decimal, loyalty_years: int) -> Decimal:
    """Return the customer-funded loyalty discount."""
    if loyalty_years < 2:
        return Decimal("0.00")

    rate = Decimal("0.05") if loyalty_years < 5 else Decimal("0.10")
    return min(subtotal * rate, Decimal("75.00"))
