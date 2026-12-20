"""Unit and integration tests for late-payment risk scoring and RiskScore persistence."""

from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import db
from app.models import Customer, Entry, RiskScore
from app.services import risk
from app.utils import today_ist
from tests.conftest import make_shop


@pytest.fixture(autouse=True)
def _reset_risk_model_cache() -> Iterator[None]:
    """Reset the cached model before and after each test."""
    risk._model = None
    yield
    risk._model = None


def _history(repay_days: int, n: int = 6, today: date | None = None) -> list[dict[str, Any]]:
    """Build n spaced credit/payment cycles with a given repayment delay in days."""
    ref = today or date(2026, 8, 1)
    entries: list[dict[str, Any]] = []
    entry_id = 1
    for idx in range(n):
        credit_date = ref - timedelta(days=360 - idx * 45)
        entries.append(
            {
                "id": entry_id,
                "type": "credit",
                "amount": Decimal("500.00"),
                "date": credit_date,
            }
        )
        entry_id += 1
        entries.append(
            {
                "id": entry_id,
                "type": "payment",
                "amount": Decimal("500.00"),
                "date": credit_date + timedelta(days=repay_days),
            }
        )
        entry_id += 1
    return entries


def _login_shop(client: FlaskClient, phone: str) -> None:
    """Authenticate the test client as the given shop."""
    resp = client.post("/login", data={"phone": phone, "password": "test-password"})
    assert resp.status_code == 302


def test_under_min_credits_returns_unknown() -> None:
    """Verify fewer than MIN_CREDITS returns unknown level and None probability."""
    entries = _history(repay_days=5, n=2)
    result = risk.score_customer(entries, date(2026, 8, 1), late_days=30)

    assert result["level"] == "unknown"
    assert result["probability"] is None
    assert result["model"] is None
    assert "Not enough history yet" in result["reasons"][0]


def test_habitual_late_payer_scores_higher_than_prompt_payer() -> None:
    """Verify a habitual late payer gets higher late probability than a prompt payer."""
    today = date(2026, 8, 1)
    late_res = risk.score_customer(_history(50, n=6, today=today), today, late_days=30)
    prompt_res = risk.score_customer(_history(5, n=6, today=today), today, late_days=30)

    assert late_res["probability"] is not None
    assert prompt_res["probability"] is not None
    assert late_res["probability"] > prompt_res["probability"]


def test_level_for_thresholds() -> None:
    """Verify level_for maps probabilities across low, medium, and high thresholds."""
    assert risk.level_for(0.0) == "low"
    assert risk.level_for(0.349) == "low"
    assert risk.level_for(0.35) == "medium"
    assert risk.level_for(0.649) == "medium"
    assert risk.level_for(0.65) == "high"
    assert risk.level_for(1.0) == "high"


def test_reasons_for_rules_cap_and_clean_fallback() -> None:
    """Verify reasons_for caps at 3 explanations and falls back cleanly for good payers."""
    triggered = risk.reasons_for(
        {
            "prev_late_ratio": 0.75,
            "avg_days_to_repay": 32.0,
            "outstanding_before": 1200.0,
            "amount_vs_avg": 2.0,
        },
        late_days=30,
    )
    assert len(triggered) == 3
    assert "75% of earlier credits were paid late" in triggered[0]
    assert "32 days to repay" in triggered[1]
    assert "Rs. 1,200 is already outstanding" in triggered[2]

    clean = risk.reasons_for(
        {
            "prev_late_ratio": 0.1,
            "avg_days_to_repay": 10.0,
            "outstanding_before": 0.0,
            "amount_vs_avg": 1.0,
        },
        late_days=30,
    )
    assert clean == ["has paid on time so far"]


def test_missing_model_file_falls_back_to_unknown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify score_customer returns unknown gracefully when MODEL_PATH does not exist."""
    monkeypatch.setattr(risk, "MODEL_PATH", tmp_path / "missing.joblib")
    risk._model = None

    result = risk.score_customer(_history(50, n=6), date(2026, 8, 1), late_days=30)

    assert result["level"] == "unknown"
    assert result["probability"] is None


def test_customer_detail_and_add_entry_risk_integration(
    app: Flask, client: FlaskClient
) -> None:
    """Verify customer_detail renders unknown vs scored risk and add_entry persists RiskScore."""
    shop = make_shop(phone="919876500050", name="Risk Shop")
    today = today_ist()

    few = Customer(shop_id=shop.id, name="New Customer")
    many = Customer(shop_id=shop.id, name="Regular Customer")
    db.session.add_all([few, many])
    db.session.flush()

    # 1-credit customer -> unknown
    db.session.add(
        Entry(
            shop_id=shop.id,
            customer_id=few.id,
            entry_type="credit",
            amount=Decimal("200.00"),
            entry_date=today - timedelta(days=5),
        )
    )

    # 4 earlier credits for Regular Customer
    for idx in range(4):
        c_date = today - timedelta(days=180 - idx * 35)
        db.session.add(
            Entry(
                shop_id=shop.id,
                customer_id=many.id,
                entry_type="credit",
                amount=Decimal("400.00"),
                entry_date=c_date,
            )
        )
        db.session.add(
            Entry(
                shop_id=shop.id,
                customer_id=many.id,
                entry_type="payment",
                amount=Decimal("400.00"),
                entry_date=c_date + timedelta(days=40),
            )
        )
    db.session.commit()

    _login_shop(client, shop.phone)

    few_html = client.get(f"/customers/{few.id}").get_data(as_text=True)
    assert "Not enough history yet" in few_html
    assert "Advisory score from a statistical model." in few_html

    many_html = client.get(f"/customers/{many.id}").get_data(as_text=True)
    assert "Not enough history yet" not in many_html
    assert "Advisory score from a statistical model." in many_html
    assert any(
        badge in many_html
        for badge in ("text-bg-success", "text-bg-warning", "text-bg-danger")
    )
    assert db.session.query(RiskScore).filter_by(customer_id=many.id).count() == 0

    post_resp = client.post(
        f"/customers/{many.id}/entries",
        data={
            "entry_type": "credit",
            "amount": "600",
            "entry_date": today.isoformat(),
        },
    )
    assert post_resp.status_code == 302
    saved = db.session.execute(
        db.select(RiskScore).filter_by(customer_id=many.id)
    ).scalar_one()
    assert saved.probability_late is not None
    assert saved.level in ("low", "medium", "high")
    assert saved.model_name == "random_forest"
