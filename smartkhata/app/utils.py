"""Shared parsing, validation, and timezone helpers for SmartKhata."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

MAX_AMOUNT = Decimal(1000000)
_IST = ZoneInfo("Asia/Kolkata")


def today_ist() -> date:
    """Return today's calendar date in Asia/Kolkata (IST)."""
    return datetime.now(_IST).date()


def normalize_phone(raw: str | None) -> str | None:
    """Normalize an Indian mobile number to '91XXXXXXXXXX' or return None."""
    if not raw:
        return None
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) == 10:
        digits = f"91{digits}"
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return digits
    return None


def parse_amount(raw: str | None) -> Decimal:
    """Parse a positive rupee amount up to MAX_AMOUNT quantized to 2 decimals."""
    cleaned = (raw or "").replace(",", "").replace(" ", "").strip()
    if not cleaned:
        raise ValueError("Amount is required.")
    try:
        amount = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError("Invalid amount.") from exc
    if not amount.is_finite() or amount <= 0 or amount > MAX_AMOUNT:
        raise ValueError(f"Amount must be greater than 0 and at most {MAX_AMOUNT}.")
    return amount.quantize(Decimal("0.01"))


def parse_date(raw: str | None, today: date | None = None) -> date:
    """Parse a YYYY-MM-DD date string and reject future dates."""
    text = (raw or "").strip()
    if len(text) != 10:
        raise ValueError("Date must be in YYYY-MM-DD format.")
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Date must be in YYYY-MM-DD format.") from exc
    reference_today = today if today is not None else today_ist()
    if parsed > reference_today:
        raise ValueError("Date cannot be in the future.")
    return parsed
