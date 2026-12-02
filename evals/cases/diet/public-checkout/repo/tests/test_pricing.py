from pricing import total


def test_price():
    assert total(3) == 6
