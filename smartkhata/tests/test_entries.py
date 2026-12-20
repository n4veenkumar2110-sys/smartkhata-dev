"""Integration tests for ledger entry creation, validation, balances, and overdue badges."""

from datetime import timedelta
from decimal import Decimal

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import db
from app.models import Customer, Entry
from app.utils import today_ist
from tests.conftest import make_shop


def _login_shop(client: FlaskClient, phone: str) -> None:
    """Authenticate the test client as the given shop."""
    resp = client.post("/login", data={"phone": phone, "password": "test-password"})
    assert resp.status_code == 302


def test_valid_entries_running_balance_and_newest_first(
    app: Flask, client: FlaskClient
) -> None:
    """Verify valid credit and payment entries update running balances accurately."""
    shop = make_shop(phone="919876500020", name="Ledger Shop")
    customer = Customer(shop_id=shop.id, name="Arun")
    db.session.add(customer)
    db.session.commit()
    _login_shop(client, shop.phone)

    today = today_ist()
    d1 = (today - timedelta(days=5)).isoformat()
    d2 = (today - timedelta(days=2)).isoformat()

    r1 = client.post(
        f"/customers/{customer.id}/entries",
        data={
            "entry_type": "credit",
            "amount": "500",
            "entry_date": d1,
            "mode": "",
            "note": "Rice bag",
        },
    )
    assert r1.status_code == 302

    r2 = client.post(
        f"/customers/{customer.id}/entries",
        data={
            "entry_type": "payment",
            "amount": "200.50",
            "entry_date": d2,
            "mode": "upi",
            "note": "Part payment",
        },
    )
    assert r2.status_code == 302

    html = client.get(f"/customers/{customer.id}").get_data(as_text=True)
    assert "Rs. 299.50" in html
    assert "Rs. 500.00" in html
    # Newest entry (d2) should appear before older entry (d1).
    assert html.index(d2) < html.index(d1)


def test_overpayment_displays_negative_balance_and_advance(
    app: Flask, client: FlaskClient
) -> None:
    """Verify overpayment renders negative net balance and an Advance note."""
    shop = make_shop(phone="919876500021", name="Advance Shop")
    customer = Customer(shop_id=shop.id, name="Babu")
    db.session.add(customer)
    db.session.commit()
    _login_shop(client, shop.phone)

    today = today_ist().isoformat()
    client.post(
        f"/customers/{customer.id}/entries",
        data={"entry_type": "credit", "amount": "100", "entry_date": today},
    )
    client.post(
        f"/customers/{customer.id}/entries",
        data={"entry_type": "payment", "amount": "140", "entry_date": today, "mode": "cash"},
    )

    html = client.get(f"/customers/{customer.id}").get_data(as_text=True)
    assert "Rs. -40.00" in html
    assert "Advance: Rs. 40.00" in html


@pytest.mark.parametrize("bad_amount", ["0", "-5", "abc", "99999999"])
def test_entry_rejects_invalid_amounts(
    app: Flask, client: FlaskClient, bad_amount: str
) -> None:
    """Verify invalid or out-of-range amounts are rejected without inserting rows."""
    shop = make_shop(phone="919876500022", name="Amount Shop")
    customer = Customer(shop_id=shop.id, name="Chitra")
    db.session.add(customer)
    db.session.commit()
    _login_shop(client, shop.phone)

    resp = client.post(
        f"/customers/{customer.id}/entries",
        data={
            "entry_type": "credit",
            "amount": bad_amount,
            "entry_date": today_ist().isoformat(),
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert db.session.query(Entry).filter_by(customer_id=customer.id).count() == 0


def test_entry_rejects_future_date_and_invalid_type(app: Flask, client: FlaskClient) -> None:
    """Verify future dates and invalid entry_type values are rejected cleanly."""
    shop = make_shop(phone="919876500023", name="Date Type Shop")
    customer = Customer(shop_id=shop.id, name="Deepa")
    db.session.add(customer)
    db.session.commit()
    _login_shop(client, shop.phone)

    tomorrow = (today_ist() + timedelta(days=1)).isoformat()
    future_resp = client.post(
        f"/customers/{customer.id}/entries",
        data={"entry_type": "credit", "amount": "100", "entry_date": tomorrow},
        follow_redirects=True,
    )
    assert "future" in future_resp.get_data(as_text=True).lower()
    assert db.session.query(Entry).filter_by(customer_id=customer.id).count() == 0

    type_resp = client.post(
        f"/customers/{customer.id}/entries",
        data={
            "entry_type": "refund",
            "amount": "100",
            "entry_date": today_ist().isoformat(),
        },
        follow_redirects=True,
    )
    assert "credit or payment" in type_resp.get_data(as_text=True)
    assert db.session.query(Entry).filter_by(customer_id=customer.id).count() == 0


def test_overdue_badge_shown_for_old_unpaid_credit(app: Flask, client: FlaskClient) -> None:
    """Verify customer detail shows Overdue badge when an open credit exceeds late_days."""
    shop = make_shop(phone="919876500024", name="Overdue Shop")
    customer = Customer(shop_id=shop.id, name="Ezhil")
    db.session.add(customer)
    db.session.flush()

    db.session.add(
        Entry(
            shop_id=shop.id,
            customer_id=customer.id,
            entry_type="credit",
            amount=Decimal("300.00"),
            entry_date=today_ist() - timedelta(days=35),
        )
    )
    db.session.commit()
    _login_shop(client, shop.phone)

    html = client.get(f"/customers/{customer.id}").get_data(as_text=True)
    assert "Overdue" in html
