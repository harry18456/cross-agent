"""Order pricing. The task is in docs/task.md."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

__all__ = ["Line", "OrderError", "parse_order"]

_SKU = re.compile(r"[A-Za-z0-9]+")


class OrderError(ValueError):
    """Invalid order input. Messages start with a stable code such as E101."""


@dataclass(frozen=True)
class Line:
    sku: str
    quantity: int
    unit_price: Decimal


def parse_order(text: str) -> list[Line]:
    lines: list[Line] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        parts = raw.split()
        if len(parts) != 3:
            raise OrderError(f"E101: line {number}: expected '<sku> <quantity> <unit_price>'")
        sku, quantity, price = parts
        if not _SKU.fullmatch(sku):
            raise OrderError(f"E102: line {number}: bad sku {sku!r}")
        if not quantity.isdigit() or int(quantity) < 1:
            raise OrderError(f"E103: line {number}: bad quantity {quantity!r}")
        try:
            unit_price = Decimal(price)
        except InvalidOperation:
            raise OrderError(f"E104: line {number}: bad unit price {price!r}") from None
        if not unit_price.is_finite() or unit_price < 0 or unit_price.as_tuple().exponent < -2:
            raise OrderError(f"E104: line {number}: bad unit price {price!r}")
        lines.append(Line(sku, int(quantity), unit_price))
    return lines
