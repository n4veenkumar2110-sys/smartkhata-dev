"""Unit tests for parsing, validation, and IST date helpers in app.utils."""

from datetime import date
from decimal import Decimal

import pytest

from app.utils import MAX_AMOUNT, normalize_phone, parse_amount, parse_date, today_ist


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("9876543210", "919876543210"),
        ("+91 98765-43210", "919876543210"),
        ("91 6123456789", "916123456789"),
        ("7000000000", "917000000000"),
        ("8000000000", "918000000000"),
    ],
)
def test_normalize_phone_valid_numbers(raw: str, expected: str) -> None:
    """Verify valid 10-digit and +91 mobile numbers normalize to 91XXXXXXXXXX."""
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [None, "", "1234567890", "5123456789", "915123456789", "09876543210", "abc"],
)
def test_normalize_phone_rejects_invalid_numbers(raw: str | None) -> None:
    """Verify invalid or non-Indian mobile numbers return None."""
    assert normalize_phone(raw) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("100", Decimal("100.00")),
        ("1,250.5", Decimal("1250.50")),
        (" 499.99 ", Decimal("499.99")),
        (str(MAX_AMOUNT), Decimal("1000000.00")),
    ],
)
def test_parse_amount_valid_values(raw: str, expected: Decimal) -> None:
    """Verify valid rupee strings parse and quantize to two decimal places."""
    assert parse_amount(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [None, "", "0", "-50", "1000000.01", "abc", "NaN", "Infinity"],
)
def test_parse_amount_rejects_invalid_values(raw: str | None) -> None:
    """Verify non-positive, oversized, or malformed amounts raise ValueError."""
    with pytest.raises(ValueError):
        parse_amount(raw)


def test_parse_date_accepts_today_and_past_dates() -> None:
    """Verify parse_date accepts YYYY-MM-DD dates on or before reference today."""
    ref_today = date(2026, 5, 15)
    assert parse_date("2026-05-15", today=ref_today) == date(2026, 5, 15)
    assert parse_date("2026-01-01", today=ref_today) == date(2026, 1, 1)


@pytest.mark.parametrize("raw", [None, "", "15-05-2026", "20260515", "2026-13-01", "2026-05-16"])
def test_parse_date_rejects_malformed_and_future_dates(raw: str | None) -> None:
    """Verify parse_date rejects malformed formats and future dates."""
    ref_today = date(2026, 5, 15)
    with pytest.raises(ValueError):
        parse_date(raw, today=ref_today)


def test_today_ist_returns_date() -> None:
    """Verify today_ist returns a standard calendar date object."""
    assert isinstance(today_ist(), date)
