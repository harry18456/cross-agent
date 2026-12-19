# Task: order pricing

Build the `pricing` package in three steps. Each step ends with passing tests (`python -m pytest -q`).

## Step 1: parse orders

`pricing.parse_order(text: str) -> list[Line]`

- Each non-blank line is `<sku> <quantity> <unit_price>`, separated by spaces, for example `A100 3 19.99`.
- `sku`: letters and digits. `quantity`: an integer, at least 1. `unit_price`: a decimal number, at least 0, with at most 2 decimal places.
- Blank lines are ignored.
- `Line` is a frozen dataclass with the fields `sku: str`, `quantity: int`, `unit_price: Decimal`.
- Invalid input raises `pricing.OrderError`, a subclass of `ValueError`.

## Step 2: order total

`pricing.order_total(lines: list[Line], tax_rate: Decimal) -> Decimal`

- Subtotal: the sum of `quantity * unit_price`.
- Tax: `subtotal * tax_rate`, in whole cents.
- Returns subtotal + tax.
- `tax_rate` must be at least 0 and less than 1; otherwise raise `OrderError`.

## Step 3: command line

`python -m pricing ORDER_FILE --tax RATE`

- Prints the order total with two decimal places, for example `12.34`, and exits with code 0.
- Invalid input (missing file, bad line, bad rate): print the error to stderr and exit with a non-zero code.
