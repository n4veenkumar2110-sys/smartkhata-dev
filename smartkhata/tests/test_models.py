"""Database model, constraint, health endpoint, and isolation tests."""

from decimal import Decimal

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy.exc import IntegrityError

from app import db
from app.models import Customer, Entry
from tests.conftest import make_shop


def test_health_returns_ok_and_security_headers(client: FlaskClient) -> None:
    """Verify GET /health returns 200 JSON and baseline security headers."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "same-origin"


@pytest.mark.parametrize("bad_amount", [Decimal("0.00"), Decimal("-10.00")])
def test_entry_rejects_non_positive_amount(app: Flask, bad_amount: Decimal) -> None:
    """Verify Entry check constraint rejects amounts less than or equal to zero."""
    shop = make_shop(phone="919000000102")
    customer = Customer(shop_id=shop.id, name="Asha")
    db.session.add(customer)
    db.session.flush()

    db.session.add(
        Entry(
            shop_id=shop.id,
            customer_id=customer.id,
            entry_type="credit",
            amount=bad_amount,
        )
    )
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_entry_rejects_invalid_entry_type(app: Flask) -> None:
    """Verify Entry check constraint rejects unknown entry_type values."""
    shop = make_shop(phone="919000000103")
    customer = Customer(shop_id=shop.id, name="Bala")
    db.session.add(customer)
    db.session.flush()

    db.session.add(
        Entry(
            shop_id=shop.id,
            customer_id=customer.id,
            entry_type="refund",
            amount=Decimal("50.00"),
        )
    )
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_duplicate_shop_phone_raises_integrity_error(app: Flask) -> None:
    """Verify unique constraint on Shop.phone rejects duplicate phone numbers."""
    make_shop(phone="919000000104", name="Shop One")

    with pytest.raises(IntegrityError):
        make_shop(phone="919000000104", name="Shop Two")
    db.session.rollback()


def test_queries_filtered_by_shop_id_isolate_tenants(app: Flask) -> None:
    """Verify filtering Customer and Entry by shop_id keeps shops isolated."""
    shop_a = make_shop(phone="919000000105", name="Shop A")
    shop_b = make_shop(phone="919000000106", name="Shop B")

    cust_a = Customer(shop_id=shop_a.id, name="Customer A")
    cust_b = Customer(shop_id=shop_b.id, name="Customer B")
    db.session.add_all([cust_a, cust_b])
    db.session.flush()

    entry_a = Entry(
        shop_id=shop_a.id,
        customer_id=cust_a.id,
        entry_type="credit",
        amount=Decimal("150.00"),
    )
    entry_b = Entry(
        shop_id=shop_b.id,
        customer_id=cust_b.id,
        entry_type="payment",
        amount=Decimal("75.00"),
    )
    db.session.add_all([entry_a, entry_b])
    db.session.commit()

    shop_a_customers = db.session.scalars(
        db.select(Customer).filter_by(shop_id=shop_a.id)
    ).all()
    shop_a_entries = db.session.scalars(
        db.select(Entry).filter_by(shop_id=shop_a.id)
    ).all()

    assert [c.name for c in shop_a_customers] == ["Customer A"]
    assert len(shop_a_entries) == 1
    assert shop_a_entries[0].amount == Decimal("150.00")
