"""Tests for leak-free ML feature extraction, censoring, and synthetic data generation."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.ml.features import FEATURES, build_rows, features_now
from app.ml.make_synthetic import make_customers, simulate


def test_build_rows_has_no_future_data_leakage() -> None:
    """Verify adding future credits and late payments never alters earlier feature rows."""
    today = date(2026, 6, 1)
    base_entries = [
        {"id": 1, "type": "credit", "amount": Decimal("200.00"), "date": date(2026, 1, 1)},
        {"id": 2, "type": "payment", "amount": Decimal("200.00"), "date": date(2026, 1, 10)},
        {"id": 3, "type": "credit", "amount": Decimal("300.00"), "date": date(2026, 2, 1)},
        {"id": 4, "type": "payment", "amount": Decimal("300.00"), "date": date(2026, 2, 15)},
    ]
    future_entries = [
        *base_entries,
        {"id": 5, "type": "credit", "amount": Decimal("900.00"), "date": date(2026, 3, 1)},
        {"id": 6, "type": "payment", "amount": Decimal("900.00"), "date": date(2026, 4, 20)},
    ]

    base_rows = build_rows(base_entries, today, late_days=30)
    with_future_rows = build_rows(future_entries, today, late_days=30)

    assert len(base_rows) == 2
    assert len(with_future_rows) == 3
    for feat in FEATURES:
        assert base_rows[0][feat] == with_future_rows[0][feat]
        assert base_rows[1][feat] == with_future_rows[1][feat]


def test_build_rows_censors_recent_unpaid_credits() -> None:
    """Verify an unpaid credit only 10 days old (when late_days=30) is skipped."""
    today = date(2026, 5, 20)
    entries = [
        {
            "id": 1,
            "type": "credit",
            "amount": Decimal("400.00"),
            "date": today - timedelta(days=45),
        },
        {
            "id": 2,
            "type": "credit",
            "amount": Decimal("250.00"),
            "date": today - timedelta(days=10),
        },
    ]

    rows = build_rows(entries, today, late_days=30)

    assert len(rows) == 1
    assert rows[0]["amount"] == 400.0
    assert rows[0]["late"] == 1


def test_exact_feature_math_across_multi_credit_history() -> None:
    """Verify exact values for all 6 features on a concrete multi-credit history."""
    today = date(2026, 6, 1)
    entries = [
        {"id": 1, "type": "credit", "amount": Decimal("100.00"), "date": date(2026, 1, 1)},
        {"id": 2, "type": "payment", "amount": Decimal("100.00"), "date": date(2026, 1, 11)},
        {"id": 3, "type": "credit", "amount": Decimal("300.00"), "date": date(2026, 2, 1)},
        {"id": 4, "type": "payment", "amount": Decimal("300.00"), "date": date(2026, 3, 13)},
        {"id": 5, "type": "credit", "amount": Decimal("400.00"), "date": date(2026, 4, 1)},
        {"id": 6, "type": "credit", "amount": Decimal("200.00"), "date": date(2026, 4, 15)},
    ]

    rows = build_rows(entries, today, late_days=30)
    assert len(rows) == 4

    fourth = rows[3]
    assert fourth["amount"] == 200.0
    assert fourth["prev_credits"] == 3.0
    assert fourth["prev_late_ratio"] == pytest.approx(0.5)
    assert fourth["avg_days_to_repay"] == pytest.approx(25.0)
    assert fourth["outstanding_before"] == 400.0
    assert fourth["amount_vs_avg"] == pytest.approx(0.75)
    assert fourth["late"] == 1

    now_feats = features_now(entries, today, late_days=30)
    assert now_feats["amount"] == 250.0
    assert now_feats["prev_credits"] == 4.0
    assert now_feats["outstanding_before"] == 600.0


def test_synthetic_generator_columns_binary_labels_and_no_pii() -> None:
    """Verify synthetic generator produces required columns, binary labels, and zero PII."""
    customers = make_customers(n=20)
    df = simulate(customers, months=6)

    expected_cols = {*FEATURES, "customer_id", "day", "late"}
    assert set(df.columns) == expected_cols
    assert len(df) > 0
    assert set(df["late"].unique()).issubset({0, 1})

    for forbidden in ("name", "phone", "gender", "area"):
        assert forbidden not in df.columns
        assert forbidden not in customers.columns
