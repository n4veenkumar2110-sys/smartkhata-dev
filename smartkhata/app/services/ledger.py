"""Plain-Python FIFO credit repayment allocation and overdue calculation helpers."""

from collections import deque
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass
class CreditResult:
    """Repayment status of a single credit entry after FIFO allocation."""

    entry_id: int
    credit_date: date
    amount: Decimal
    outstanding: Decimal
    repaid_on: date | None = None
    days_to_repay: int | None = None


def allocate_fifo(entries: list[dict[str, Any]]) -> tuple[list[CreditResult], Decimal]:
    """Allocate payments to oldest open credits first and return results plus advance."""
    ordered = sorted(entries, key=lambda x: (x["date"], x["id"]))
    results: list[CreditResult] = []
    open_credits: deque[CreditResult] = deque()
    advance = Decimal("0.00")

    for entry in ordered:
        amount = Decimal(entry["amount"])
        if entry["type"] == "credit":
            credit = CreditResult(
                entry_id=entry["id"],
                credit_date=entry["date"],
                amount=amount,
                outstanding=amount,
            )
            results.append(credit)
            open_credits.append(credit)
        elif entry["type"] == "payment":
            remaining = amount
            while remaining > Decimal("0.00") and open_credits:
                oldest = open_credits[0]
                applied = min(remaining, oldest.outstanding)
                oldest.outstanding -= applied
                remaining -= applied
                if oldest.outstanding == Decimal("0.00"):
                    oldest.repaid_on = entry["date"]
                    oldest.days_to_repay = (entry["date"] - oldest.credit_date).days
                    open_credits.popleft()
            advance += remaining

    return results, advance


def is_late(result: CreditResult, today: date, late_days: int = 30) -> bool:
    """Return True if a credit was repaid after late_days or remains unpaid past late_days."""
    if result.repaid_on is not None:
        return (result.days_to_repay or 0) > late_days
    return (today - result.credit_date).days > late_days


def is_customer_overdue(
    results: list[CreditResult],
    today: date,
    late_days: int = 30,
) -> bool:
    """Return True if any open credit still has balance older than late_days."""
    return any(
        result.outstanding > Decimal("0.00")
        and (today - result.credit_date).days > late_days
        for result in results
    )
