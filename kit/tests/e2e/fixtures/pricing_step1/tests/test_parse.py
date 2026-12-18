from decimal import Decimal

import pytest

from pricing import Line, OrderError, parse_order


def test_parses_lines_and_skips_blanks():
    assert parse_order("A100 3 19.99\n\nB2 1 0.50\n") == [
        Line("A100", 3, Decimal("19.99")),
        Line("B2", 1, Decimal("0.50")),
    ]


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("A100 3", "E101"),
        ("A-1 3 1.00", "E102"),
        ("A100 0 1.00", "E103"),
        ("A100 3 1.999", "E104"),
    ],
)
def test_rejects_bad_lines(text, code):
    with pytest.raises(OrderError, match=f"^{code}:"):
        parse_order(text)
