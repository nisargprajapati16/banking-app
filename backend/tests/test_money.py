from __future__ import annotations

from decimal import Decimal

import pytest

from app.core.money import format_cents_to_usd, parse_usd_to_cents


@pytest.mark.parametrize(
    ("raw", "expected_cents"),
    [
        ("0.01", 1),
        ("50.25", 5025),
        ("100", 10000),
        ("100.5", 10050),
        ("100.50", 10050),
        (" 42.10 ", 4210),
        (100, 10000),
        (1, 100),
        (50.25, 5025),
        (10.5, 1050),
        (Decimal("12.34"), 1234),
        ("1000000000.00", 100_000_000_000),
    ],
)
def test_parse_usd_to_cents_valid(raw: object, expected_cents: int) -> None:
    assert parse_usd_to_cents(raw) == expected_cents


@pytest.mark.parametrize(
    "raw",
    [
        True,
        False,
        None,
        "",
        "   ",
        "0",
        "0.00",
        0,
        0.0,
        "-10.00",
        -5,
        -0.01,
        "12.345",
        "10.500",
        10.999,
        "abc",
        "$50.00",
        "1e2",
        "1_000",
        float("nan"),
        float("inf"),
        float("-inf"),
        Decimal("NaN"),
        Decimal("Infinity"),
        "1000000000.01",
    ],
)
def test_parse_usd_to_cents_invalid(raw: object) -> None:
    with pytest.raises(ValueError):
        parse_usd_to_cents(raw)


@pytest.mark.parametrize(
    ("cents", "expected"),
    [
        (0, "0.00"),
        (1, "0.01"),
        (10, "0.10"),
        (100, "1.00"),
        (15025, "150.25"),
        (-505, "-5.05"),
    ],
)
def test_format_cents_to_usd(cents: int, expected: str) -> None:
    assert format_cents_to_usd(cents) == expected


def test_format_cents_rejects_non_int() -> None:
    with pytest.raises(TypeError):
        format_cents_to_usd(True)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        format_cents_to_usd(10.5)  # type: ignore[arg-type]
