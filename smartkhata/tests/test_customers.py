"""Customer CRUD, validation, XSS escaping, and soft-delete tests."""

from urllib.parse import urlparse

from flask import Flask
from flask.testing import FlaskClient

from app import db
from app.models import Customer
from tests.conftest import make_shop


def _login_shop(client: FlaskClient, phone: str) -> None:
    """Authenticate the test client as the given shop."""
    resp = client.post("/login", data={"phone": phone, "password": "test-password"})
    assert resp.status_code == 302


def test_add_customer_valid_data_and_consent_redirects_to_detail(
    app: Flask, client: FlaskClient
) -> None:
    """Verify valid customer creation persists fields and redirects to detail page."""
    shop = make_shop(phone="919876500010", name="Lakshmi Stores")
    _login_shop(client, shop.phone)

    resp = client.post(
        "/customers",
        data={
            "name": "  Suresh Kumar  ",
            "phone": "9876543210",
            "notes": "Regular monthly credit",
            "consent": "1",
        },
    )

    assert resp.status_code == 302
    customer = db.session.execute(
        db.select(Customer).filter_by(shop_id=shop.id, name="Suresh Kumar")
    ).scalar_one()
    assert urlparse(resp.headers["Location"]).path == f"/customers/{customer.id}"
    assert customer.phone == "919876543210"
    assert customer.consent_messaging is True
    assert customer.notes == "Regular monthly credit"

    detail_html = client.get(f"/customers/{customer.id}").get_data(as_text=True)
    assert "Suresh Kumar" in detail_html
    assert "919876543210" in detail_html
    assert "Consent Given" in detail_html


def test_add_customer_validation_blank_name_invalid_phone_and_blank_phone(
    app: Flask, client: FlaskClient
) -> None:
    """Verify blank name and bad phone are rejected while blank phone is accepted."""
    shop = make_shop(phone="919876500011", name="Validation Shop")
    _login_shop(client, shop.phone)

    blank_name_resp = client.post(
        "/customers",
        data={"name": "   ", "phone": "9876543210"},
    )
    assert blank_name_resp.status_code == 200
    assert "Customer name is required." in blank_name_resp.get_data(as_text=True)
    assert db.session.query(Customer).filter_by(shop_id=shop.id).count() == 0

    bad_phone_resp = client.post(
        "/customers",
        data={"name": "Meena", "phone": "12345"},
    )
    assert bad_phone_resp.status_code == 200
    assert "valid 10-digit Indian mobile number" in bad_phone_resp.get_data(as_text=True)
    assert db.session.query(Customer).filter_by(shop_id=shop.id).count() == 0

    no_phone_resp = client.post(
        "/customers",
        data={"name": "Meena", "phone": ""},
    )
    assert no_phone_resp.status_code == 302
    customer = db.session.execute(
        db.select(Customer).filter_by(shop_id=shop.id, name="Meena")
    ).scalar_one()
    assert customer.phone is None
    assert customer.consent_messaging is False


def test_customer_name_xss_is_escaped(app: Flask, client: FlaskClient) -> None:
    """Verify script tags in customer names are HTML-escaped on list and detail pages."""
    shop = make_shop(phone="919876500012", name="XSS Shop")
    _login_shop(client, shop.phone)

    payload = "<script>alert(1)</script>"
    resp = client.post("/customers", data={"name": payload, "phone": ""})
    assert resp.status_code == 302

    list_html = client.get("/customers").get_data(as_text=True)
    detail_html = client.get(resp.headers["Location"]).get_data(as_text=True)

    for html in (list_html, detail_html):
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
        assert payload not in html


def test_edit_and_soft_delete_customer(app: Flask, client: FlaskClient) -> None:
    """Verify editing updates fields and soft-delete hides record without deleting row."""
    shop = make_shop(phone="919876500013", name="Lifecycle Shop")
    customer = Customer(shop_id=shop.id, name="Old Name", phone=None, consent_messaging=False)
    db.session.add(customer)
    db.session.commit()

    _login_shop(client, shop.phone)

    edit_resp = client.post(
        f"/customers/{customer.id}/edit",
        data={
            "name": "New Name",
            "phone": "9876500099",
            "notes": "Updated note",
            "consent": "1",
        },
    )
    assert edit_resp.status_code == 302
    assert urlparse(edit_resp.headers["Location"]).path == f"/customers/{customer.id}"

    db.session.refresh(customer)
    assert customer.name == "New Name"
    assert customer.phone == "919876500099"
    assert customer.notes == "Updated note"
    assert customer.consent_messaging is True

    delete_resp = client.post(f"/customers/{customer.id}/delete")
    assert delete_resp.status_code == 302
    assert urlparse(delete_resp.headers["Location"]).path == "/customers"

    db.session.expire_all()
    archived = db.session.get(Customer, customer.id)
    assert archived is not None
    assert archived.is_active is False

    assert "New Name" not in client.get("/customers").get_data(as_text=True)
    assert client.get(f"/customers/{customer.id}").status_code == 404
