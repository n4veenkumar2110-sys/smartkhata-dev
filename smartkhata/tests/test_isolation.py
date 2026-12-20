"""Multi-tenant shop isolation tests for customer routes."""

from flask import Flask
from flask.testing import FlaskClient

from app import db
from app.models import Customer, Entry, Reminder
from app.utils import today_ist
from tests.conftest import make_shop


def _login_shop(client: FlaskClient, phone: str) -> None:
    """Authenticate the test client as the seeded test shop."""
    resp = client.post("/login", data={"phone": phone, "password": "test-password"})
    assert resp.status_code == 302


def test_shop_b_gets_404_on_shop_a_customer_routes(app: Flask, client: FlaskClient) -> None:
    """Verify Shop B receives 404 on Shop A customer detail, edit, and delete routes."""
    shop_a = make_shop(phone="919876500001", name="Shop A")
    make_shop(phone="919876500002", name="Shop B")

    cust_a = Customer(shop_id=shop_a.id, name="Ramesh", phone="919876511111")
    db.session.add(cust_a)
    db.session.commit()

    _login_shop(client, "919876500002")

    assert client.get(f"/customers/{cust_a.id}").status_code == 404
    assert client.get(f"/customers/{cust_a.id}/edit").status_code == 404
    assert (
        client.post(
            f"/customers/{cust_a.id}/edit",
            data={"name": "Tampered Name", "phone": ""},
        ).status_code
        == 404
    )
    assert client.post(f"/customers/{cust_a.id}/delete").status_code == 404

    db.session.refresh(cust_a)
    assert cust_a.name == "Ramesh"
    assert cust_a.is_active is True


def test_shop_b_search_never_returns_shop_a_customers(app: Flask, client: FlaskClient) -> None:
    """Verify /customers?q= search filters strictly by current shop_id."""
    shop_a = make_shop(phone="919876500003", name="Shop A")
    shop_b = make_shop(phone="919876500004", name="Shop B")

    db.session.add(Customer(shop_id=shop_a.id, name="Priya Traders"))
    db.session.add(Customer(shop_id=shop_b.id, name="Karthik Store"))
    db.session.commit()

    _login_shop(client, "919876500004")

    response = client.get("/customers?q=Priya")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Priya Traders" not in html
    assert "Karthik Store" not in html


def test_shop_b_gets_404_when_adding_entry_to_shop_a_customer(
    app: Flask, client: FlaskClient
) -> None:
    """Verify Shop B receives 404 when posting a ledger entry to Shop A's customer."""
    shop_a = make_shop(phone="919876500005", name="Shop A")
    make_shop(phone="919876500006", name="Shop B")

    cust_a = Customer(shop_id=shop_a.id, name="Sundar")
    db.session.add(cust_a)
    db.session.commit()

    _login_shop(client, "919876500006")

    resp = client.post(
        f"/customers/{cust_a.id}/entries",
        data={
            "entry_type": "credit",
            "amount": "250",
            "entry_date": today_ist().isoformat(),
        },
    )
    assert resp.status_code == 404
    assert db.session.query(Entry).filter_by(customer_id=cust_a.id).count() == 0


def test_shop_b_gets_404_on_shop_a_customer_statement(
    app: Flask, client: FlaskClient
) -> None:
    """Verify Shop B receives 404 on Shop A's printable customer statement."""
    shop_a = make_shop(phone="919876500007", name="Shop A")
    make_shop(phone="919876500008", name="Shop B")

    cust_a = Customer(shop_id=shop_a.id, name="Private Customer")
    db.session.add(cust_a)
    db.session.commit()

    _login_shop(client, "919876500008")
    assert client.get(f"/customers/{cust_a.id}/statement").status_code == 404


def test_shop_b_gets_404_on_shop_a_customer_remind(
    app: Flask, client: FlaskClient
) -> None:
    """Verify Shop B receives 404 when posting a reminder for Shop A's customer."""
    shop_a = make_shop(phone="919876500009", name="Shop A")
    make_shop(phone="919876500010", name="Shop B")

    cust_a = Customer(
        shop_id=shop_a.id,
        name="Consenting A",
        phone="919876588888",
        consent_messaging=True,
    )
    db.session.add(cust_a)
    db.session.commit()

    _login_shop(client, "919876500010")
    resp = client.post(f"/customers/{cust_a.id}/remind", data={"language": "en", "tone": "polite"})
    assert resp.status_code == 404
    assert db.session.query(Reminder).filter_by(customer_id=cust_a.id).count() == 0
