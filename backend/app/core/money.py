from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation

MAX_AMOUNT_CENTS = 100_000_000_000  # $1,000,000,000.00
_DECIMAL_STRING_RE = re.compile(r"^[+-]?\d+(?:\.\d+)?$")


def parse_usd_to_cents(raw: object) -> int:
    """Parse a USD string, int, finite float, or Decimal into strictly positive integer cents.

    Rejects booleans, null, non-finite numbers, values <= 0, values with > 2 decimal places,
    and values exceeding $1,000,000,000.00.
    """
    if isinstance(raw, bool) or raw is None:
        raise ValueError("Amount must be a positive decimal string or number.")

    if isinstance(raw, Decimal):
        if not raw.is_finite():
            raise ValueError("Amount must be a finite number.")
        dec = raw
    elif isinstance(raw, int):
        dec = Decimal(raw)
    elif isinstance(raw, float):
        if not math.isfinite(raw):
            raise ValueError("Amount must be a finite number.")
        dec = Decimal(str(raw))
    elif isinstance(raw, str):
        stripped = raw.strip()
        if not stripped or not _DECIMAL_STRING_RE.match(stripped):
            raise ValueError("Amount must be a valid decimal number.")
        try:
            dec = Decimal(stripped)
        except InvalidOperation as exc:
            raise ValueError("Amount must be a valid decimal number.") from exc
    else:
        raise ValueError("Amount must be a positive decimal string or number.")

    if not dec.is_finite():
        raise ValueError("Amount must be a finite number.")

    if dec <= Decimal("0"):
        raise ValueError("Amount must be greater than 0.00.")

    exponent = dec.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -2:
        raise ValueError("Amount must have at most 2 decimal places.")

    cents = int((dec * 100).to_integral_exact())
    if cents <= 0:
        raise ValueError("Amount must be greater than 0.00.")
    if cents > MAX_AMOUNT_CENTS:
        raise ValueError("Amount exceeds maximum allowed limit of 1000000000.00.")
    return cents


def format_cents_to_usd(cents: int) -> str:
    """Format integer cents into an exact 2-decimal USD string (e.g., 15025 -> '150.25')."""
    if isinstance(cents, bool) or not isinstance(cents, int):
        raise TypeError("cents must be an integer.")
    sign = "-" if cents < 0 else ""
    abs_cents = abs(cents)
    dollars = abs_cents // 100
    remainder = abs_cents % 100
    return f"{sign}{dollars}.{remainder:02d}"
