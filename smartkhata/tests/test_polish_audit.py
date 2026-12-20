"""Tests for Tamil/English UI i18n toggle, empty states, and non-PII AuditLog."""

from decimal import Decimal

from flask import Flask
from flask.testing import FlaskClient

from app import db
from app.models import AuditLog, Customer, Entry, Shop
from app.utils import today_ist


def test_ui_language_toggle_switches_to_tamil_and_back(
    app: Flask, client: FlaskClient
) -> None:
    """Verify POST /ui-language toggles Tamil labels on / and switches back to EN."""
    client.post(
        "/register",
        data={
            "shop_name": "Kaveri Stores",
            "owner_name": "Naveen",
            "phone": "9876543290",
            "password": "strongpass1",
        },
    )

    en_html = client.get("/").get_data(as_text=True)
    assert "Total Outstanding" in en_html
    assert "Dashboard" in en_html

    switch_ta = client.post("/ui-language", data={"lang": "ta"}, follow_redirects=True)
    ta_html = switch_ta.get_data(as_text=True)
    assert switch_ta.status_code == 200
    assert "மொத்த நிலுவை" in ta_html
    assert "முகப்பு" in ta_html
    assert "வாடிக்கையாளர்கள்" in ta_html

    switch_en = client.post("/ui-language", data={"lang": "en"}, follow_redirects=True)
    back_en_html = switch_en.get_data(as_text=True)
    assert "Total Outstanding" in back_en_html
    assert "Dashboard" in back_en_html


def test_empty_states_render_cleanly_for_brand_new_shop(
    app: Flask, client: FlaskClient
) -> None:
    """Verify dashboard, customers, search, and customer detail show clean empty states."""
    client.post(
        "/register",
        data={
            "shop_name": "Fresh Mart",
            "owner_name": "Naveen",
            "phone": "9876543291",
            "password": "strongpass1",
        },
    )

    dash_html = client.get("/").get_data(as_text=True)
    assert "No outstanding customer dues yet." in dash_html
    assert "No monthly transactions yet." in dash_html

    cust_html = client.get("/customers").get_data(as_text=True)
    assert "No customers added yet." in cust_html

    search_html = client.get("/customers?q=Nonexistent").get_data(as_text=True)
    assert "No matching customers found." in search_html

    client.post("/customers", data={"name": "Zero Entry Customer", "phone": ""})
    customer = db.session.execute(
        db.select(Customer).filter_by(name="Zero Entry Customer")
    ).scalar_one()
    detail_html = client.get(f"/customers/{customer.id}").get_data(as_text=True)
    assert "No ledger entries recorded yet." in detail_html


def test_audit_log_records_shop_scoped_actions_without_pii(
    app: Flask, client: FlaskClient
) -> None:
    """Verify AuditLog tracks key actions scoped by shop_id with zero customer PII."""
    client.post(
        "/register",
        data={
            "shop_name": "Audit Shop A",
            "owner_name": "Owner A",
            "phone": "9876543292",
            "password": "strongpass1",
        },
    )
    client.post("/logout")
    client.post("/login", data={"phone": "9876543292", "password": "strongpass1"})

    client.post(
        "/customers",
        data={"name": "Vikram", "phone": "9876543219", "consent": "1"},
    )
    shop_a = db.session.execute(db.select(Shop).filter_by(phone="919876543292")).scalar_one()
    cust = db.session.execute(
        db.select(Customer).filter_by(shop_id=shop_a.id, name="Vikram")
    ).scalar_one()

    db.session.add(
        Entry(
            shop_id=shop_a.id,
            customer_id=cust.id,
            entry_type="credit",
            amount=Decimal("450.00"),
            entry_date=today_ist(),
        )
    )
    db.session.commit()

    assert client.get("/export/entries.csv").status_code == 200
    assert client.post(f"/customers/{cust.id}/delete").status_code == 302

    # Register a second shop to ensure shop_id filtering isolates audit records.
    client.post("/logout")
    client.post(
        "/register",
        data={
            "shop_name": "Audit Shop B",
            "owner_name": "Owner B",
            "phone": "9876543293",
            "password": "strongpass1",
        },
    )

    shop_a_logs = (
        AuditLog.query.filter_by(shop_id=shop_a.id).order_by(AuditLog.id.asc()).all()
    )
    actions = [row.action for row in shop_a_logs]
    assert actions == ["register", "login_success", "export_csv", "customer_delete"]
    assert shop_a_logs[-1].target == f"customer:{cust.id}"

    for row in AuditLog.query.all():
        serialized = f"{row.action}|{row.target}|{row.ip_address}"
        assert "Vikram" not in serialized
        assert "9876543219" not in serialized
        assert "450" not in serialized
