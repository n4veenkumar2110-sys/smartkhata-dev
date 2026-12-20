"""Unit tests for pure-Python FIFO repayment allocation and overdue helpers."""

from datetime import date, timedelta
from decimal import Decimal

from app.services.ledger import (
    CreditResult,
    allocate_fifo,
    is_customer_overdue,
    is_late,
)


def test_partial_payments_settle_oldest_credit_first() -> None:
    """Verify FIFO allocation settles the earliest open credit before newer ones."""
    entries = [
        {"id": 2, "type": "credit", "amount": Decimal("200.00"), "date": date(2026, 1, 5)},
        {"id": 1, "type": "credit", "amount": Decimal("100.00"), "date": date(2026, 1, 1)},
        {"id": 3, "type": "payment", "amount": Decimal("60.00"), "date": date(2026, 1, 6)},
        {"id": 4, "type": "payment", "amount": Decimal("90.00"), "date": date(2026, 1, 10)},
    ]

    results, advance = allocate_fifo(entries)

    assert advance == Decimal("0.00")
    assert len(results) == 2

    first, second = results
    assert first.entry_id == 1
    assert first.outstanding == Decimal("0.00")
    assert first.repaid_on == date(2026, 1, 10)
    assert first.days_to_repay == 9

    assert second.entry_id == 2
    assert second.outstanding == Decimal("150.00")
    assert second.repaid_on is None
    assert second.days_to_repay is None


def test_exact_payment_closes_credit() -> None:
    """Verify exact payment zeroes outstanding balance and records repayment date."""
    entries = [
        {"id": 1, "type": "credit", "amount": Decimal("250.00"), "date": date(2026, 2, 1)},
        {"id": 2, "type": "payment", "amount": Decimal("250.00"), "date": date(2026, 2, 11)},
    ]

    results, advance = allocate_fifo(entries)

    assert advance == Decimal("0.00")
    assert results[0].outstanding == Decimal("0.00")
    assert results[0].repaid_on == date(2026, 2, 11)
    assert results[0].days_to_repay == 10


def test_overpayment_adds_to_advance() -> None:
    """Verify excess payment beyond all open credits accumulates in advance."""
    entries = [
        {"id": 1, "type": "credit", "amount": Decimal("100.00"), "date": date(2026, 3, 1)},
        {"id": 2, "type": "payment", "amount": Decimal("175.50"), "date": date(2026, 3, 4)},
    ]

    results, advance = allocate_fifo(entries)

    assert results[0].outstanding == Decimal("0.00")
    assert results[0].repaid_on == date(2026, 3, 4)
    assert advance == Decimal("75.50")


def test_is_late_boundary_and_unpaid_credit_over_time() -> None:
    """Verify is_late boundary at 30 vs 31 days for both unpaid and repaid credits."""
    credit_date = date(2026, 1, 1)
    unpaid = CreditResult(
        entry_id=1,
        credit_date=credit_date,
        amount=Decimal("100.00"),
        outstanding=Decimal("100.00"),
    )
    assert is_late(unpaid, credit_date + timedelta(days=30), late_days=30) is False
    assert is_late(unpaid, credit_date + timedelta(days=31), late_days=30) is True

    repaid_on_day_30 = CreditResult(
        entry_id=2,
        credit_date=credit_date,
        amount=Decimal("100.00"),
        outstanding=Decimal("0.00"),
        repaid_on=credit_date + timedelta(days=30),
        days_to_repay=30,
    )
    repaid_on_day_31 = CreditResult(
        entry_id=3,
        credit_date=credit_date,
        amount=Decimal("100.00"),
        outstanding=Decimal("0.00"),
        repaid_on=credit_date + timedelta(days=31),
        days_to_repay=31,
    )
    assert is_late(repaid_on_day_30, credit_date + timedelta(days=60), late_days=30) is False
    assert is_late(repaid_on_day_31, credit_date + timedelta(days=60), late_days=30) is True


def test_is_customer_overdue_ignores_settled_credits() -> None:
    """Verify settled credits do not make a customer overdue even if paid late."""
    today = date(2026, 4, 15)
    settled_late = CreditResult(
        entry_id=1,
        credit_date=date(2026, 1, 1),
        amount=Decimal("100.00"),
        outstanding=Decimal("0.00"),
        repaid_on=date(2026, 3, 1),
        days_to_repay=59,
    )
    recent_open = CreditResult(
        entry_id=2,
        credit_date=today - timedelta(days=10),
        amount=Decimal("50.00"),
        outstanding=Decimal("50.00"),
    )
    assert is_customer_overdue([settled_late, recent_open], today, late_days=30) is False

    old_open = CreditResult(
        entry_id=3,
        credit_date=today - timedelta(days=31),
        amount=Decimal("50.00"),
        outstanding=Decimal("50.00"),
    )
    assert is_customer_overdue([settled_late, old_open], today, late_days=30) is True
