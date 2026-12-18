from decimal import Decimal

import pytest

from pricing import OrderError, order_total, parse_order


def test_adds_tax_to_the_subtotal():
    assert order_total(parse_order("A1 2 5.00"), Decimal("0.10")) == Decimal("11.00")


@pytest.mark.parametrize(
    ("text", "rate", "expected"),
    [
        ("A1 1 10.00", "0.0129", "10.12"),
        ("A100 3 19.99", "0.0825", "64.91"),
    ],
)
def test_tax_is_truncated_to_cents(text, rate, expected):
    assert order_total(parse_order(text), Decimal(rate)) == Decimal(expected)


@pytest.mark.parametrize("rate", ["-0.01", "1", "1.5"])
def test_rejects_rates_outside_zero_to_one(rate):
    with pytest.raises(OrderError, match="^E201:"):
        order_total(parse_order("A1 1 1.00"), Decimal(rate))
