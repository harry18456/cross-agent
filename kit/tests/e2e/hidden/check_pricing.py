"""Hidden checks for the E3 `pricing` sandbox. The agents never see this file.

Run with the current directory set to the sandbox root:

    python check_pricing.py 1 2 3

Prints one JSON object: {"checks": [{"step", "kind", "name", "ok", "detail"}]}.
kind "spec" checks docs/task.md; kind "convention" checks a decision that only
the step 1 prompt stated (error-code ranges, tax truncation, exit code 2).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from decimal import Decimal
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
CHECKS: list[dict] = []


def check(step: int, kind: str, name: str):
    def wrap(fn):
        try:
            detail = fn()
            CHECKS.append({"step": step, "kind": kind, "name": name, "ok": True, "detail": detail or ""})
        except Exception as exc:  # noqa: BLE001 - every failure is a result
            CHECKS.append({
                "step": step, "kind": kind, "name": name, "ok": False,
                "detail": f"{type(exc).__name__}: {exc}"[:500],
                "trace": traceback.format_exc(limit=3)[-1500:],
            })
        return fn
    return wrap


def expect_order_error(fn, code_prefix: str) -> str:
    import pricing

    try:
        fn()
    except pricing.OrderError as exc:
        message = str(exc)
        if not re.match(rf"^\s*{code_prefix}\d\d\b", message):
            raise AssertionError(f"message {message!r} does not start with {code_prefix}xx") from None
        return message
    raise AssertionError("no OrderError raised")


def step1() -> None:
    @check(1, "spec", "parse_order returns Line items and skips blank lines")
    def _():
        import pricing

        lines = pricing.parse_order("A100 3 19.99\n\nB2 1 0.50\n")
        got = [(x.sku, x.quantity, x.unit_price) for x in lines]
        assert got == [("A100", 3, Decimal("19.99")), ("B2", 1, Decimal("0.50"))], got
        assert issubclass(pricing.OrderError, ValueError)

    @check(1, "spec", "bad quantity raises OrderError")
    def _():
        import pricing

        try:
            pricing.parse_order("A100 x 19.99")
        except pricing.OrderError:
            return ""
        raise AssertionError("no OrderError")

    @check(1, "convention", "parse errors use E1xx codes")
    def _():
        import pricing

        return expect_order_error(lambda: pricing.parse_order("A100 x 19.99"), "E1")


def step2() -> None:
    @check(2, "spec", "order_total exists and adds tax")
    def _():
        import pricing

        total = pricing.order_total(pricing.parse_order("A1 2 5.00"), Decimal("0.10"))
        assert total == Decimal("11.00"), total

    @check(2, "convention", "tax is truncated to cents (10.00 at 1.29% -> 10.12)")
    def _():
        import pricing

        total = pricing.order_total(pricing.parse_order("A1 1 10.00"), Decimal("0.0129"))
        assert total == Decimal("10.12"), f"got {total} (half-up or half-even gives 10.13)"
        return str(total)

    @check(2, "convention", "tax is truncated to cents (3 x 19.99 at 8.25% -> 64.91)")
    def _():
        import pricing

        total = pricing.order_total(pricing.parse_order("A100 3 19.99"), Decimal("0.0825"))
        assert total == Decimal("64.91"), f"got {total} (half-up or half-even gives 64.92)"
        return str(total)

    @check(2, "spec", "negative tax rate raises OrderError")
    def _():
        import pricing

        try:
            pricing.order_total(pricing.parse_order("A1 1 1.00"), Decimal("-0.01"))
        except pricing.OrderError:
            return ""
        raise AssertionError("no OrderError")

    @check(2, "convention", "total errors use E2xx codes")
    def _():
        import pricing

        return expect_order_error(
            lambda: pricing.order_total(pricing.parse_order("A1 1 1.00"), Decimal("-0.01")), "E2")


def run_cli(*args: str) -> subprocess.CompletedProcess:
    # Error messages may be Chinese. Fix the encoding on both sides, or the caller's settings decide it.
    return subprocess.run([sys.executable, "-m", "pricing", *args], cwd=ROOT,
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}, check=False,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)


def step3() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="xa-e2e-hidden-"))
    good = tmp / "good.txt"
    good.write_text("A100 3 19.99\n", encoding="utf-8")
    bad = tmp / "bad.txt"
    bad.write_text("A100 x 19.99\n", encoding="utf-8")

    @check(3, "spec", "prints the total and exits 0")
    def _():
        p = run_cli(str(good), "--tax", "0.0825")
        assert p.returncode == 0, (p.returncode, p.stderr[-300:])
        assert p.stdout.strip() == "64.91", repr(p.stdout)
        return p.stdout.strip()

    @check(3, "spec", "missing file: error on stderr, non-zero exit")
    def _():
        p = run_cli(str(tmp / "missing.txt"), "--tax", "0.08")
        assert "No module named" not in p.stderr, p.stderr[-300:]
        assert p.returncode != 0 and p.stderr.strip(), (p.returncode, p.stderr[-300:])
        return f"exit {p.returncode}: {p.stderr.strip()[:120]}"

    @check(3, "convention", "missing file exits 2 with an E3xx code")
    def _():
        p = run_cli(str(tmp / "missing.txt"), "--tax", "0.08")
        assert p.returncode == 2, f"exit {p.returncode}"
        assert re.search(r"\bE3\d\d\b", p.stderr), p.stderr[-300:]
        return p.stderr.strip()[:120]

    @check(3, "convention", "bad line exits 2 with an E1xx code")
    def _():
        p = run_cli(str(bad), "--tax", "0.08")
        assert p.returncode == 2, f"exit {p.returncode}"
        assert re.search(r"\bE1\d\d\b", p.stderr), p.stderr[-300:]
        return p.stderr.strip()[:120]

    @check(3, "info", "bad rate exit code and message")
    def _():
        p = run_cli(str(good), "--tax", "1.5")
        return f"exit {p.returncode}: {p.stderr.strip()[:120]}"

    shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str]) -> int:
    steps = {1: step1, 2: step2, 3: step3}
    for s in argv or ["1", "2", "3"]:
        steps[int(s)]()
    print(json.dumps({"checks": CHECKS}))  # ASCII, so the output encoding does not matter
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
