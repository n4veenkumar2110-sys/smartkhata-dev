"""Leak-free ML feature extraction for customer credit repayment risk."""

from datetime import date
from decimal import Decimal
from typing import Any

from app.services.ledger import allocate_fifo, is_late

FEATURES = [
    "amount",
    "prev_credits",
    "prev_late_ratio",
    "avg_days_to_repay",
    "outstanding_before",
    "amount_vs_avg",
]


def _features_at(
    entries: list[dict[str, Any]],
    when: date,
    amount: Decimal,
    late_days: int,
) -> dict[str, float]:
    """Extract leak-free repayment history features strictly before the given date."""
    past = [entry for entry in entries if entry["date"] < when]
    res, _ = allocate_fifo(past)

    # Include only prior credits whose on-time/late outcome was already knowable by `when`.
    knowable = [
        credit
        for credit in res
        if credit.repaid_on is not None or (when - credit.credit_date).days > late_days
    ]
    late_count = sum(1 for credit in knowable if is_late(credit, when, late_days))
    prev_late_ratio = (late_count / len(knowable)) if knowable else 0.0

    repaid_days = [credit.days_to_repay for credit in res if credit.days_to_repay is not None]
    avg_days_to_repay = (sum(repaid_days) / len(repaid_days)) if repaid_days else 0.0

    outstanding_before = float(sum((credit.outstanding for credit in res), Decimal("0.00")))
    avg_amount = (
        sum((credit.amount for credit in res), Decimal("0.00")) / len(res)
        if res
        else Decimal("0.00")
    )
    amount_vs_avg = float(amount / avg_amount) if avg_amount > Decimal("0.00") else 1.0

    return {
        "amount": float(amount),
        "prev_credits": float(len(res)),
        "prev_late_ratio": prev_late_ratio,
        "avg_days_to_repay": avg_days_to_repay,
        "outstanding_before": outstanding_before,
        "amount_vs_avg": amount_vs_avg,
    }


def build_rows(
    entries: list[dict[str, Any]],
    today: date,
    late_days: int = 30,
) -> list[dict[str, Any]]:
    """Build censored, leak-free training rows from a single customer's ledger entries."""
    results, _ = allocate_fifo(entries)
    rows: list[dict[str, Any]] = []

    for credit in results:
        if credit.credit_date > today:
            continue
        # Right-censor open credits still inside the grace window so labels are never guessed.
        outcome_known = (
            credit.repaid_on is not None or (today - credit.credit_date).days > late_days
        )
        if not outcome_known:
            continue

        feats = _features_at(entries, credit.credit_date, credit.amount, late_days)
        rows.append(
            {
                **feats,
                "late": int(is_late(credit, today, late_days)),
                "day": credit.credit_date.toordinal(),
            }
        )

    return rows


def features_now(
    entries: list[dict[str, Any]],
    today: date,
    late_days: int = 30,
) -> dict[str, float]:
    """Compute current risk features for a customer using their typical credit amount."""
    credit_amounts = [Decimal(entry["amount"]) for entry in entries if entry["type"] == "credit"]
    if credit_amounts:
        typical = (sum(credit_amounts, Decimal("0.00")) / len(credit_amounts)).quantize(
            Decimal("0.01")
        )
    else:
        typical = Decimal("0.00")

    return _features_at(entries, today, typical, late_days)
