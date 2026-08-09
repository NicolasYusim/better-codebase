from decimal import Decimal


def partner_rebate(subtotal: Decimal, quarterly_units: int) -> Decimal:
    """Return the supplier-funded quarterly partner rebate."""
    if quarterly_units < 100:
        return Decimal("0.00")

    rate = Decimal("0.05") if quarterly_units < 500 else Decimal("0.10")
    return min(subtotal * rate, Decimal("500.00"))
