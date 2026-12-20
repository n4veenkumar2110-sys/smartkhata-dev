"""Dashboard KPI, monthly summary, CSV export, statement, and pagination tests."""

import csv
import io
from datetime import timedelta
from decimal import Decimal

from flask import Flask
from flask.testing import FlaskClient

from app import db
from app.main import monthly_summary
from app.models import Customer, Entry
from app.utils import today_ist
from tests.conftest import make_shop


def _login_shop(client: FlaskClient, phone: str) -> None:
    """Authenticate the test client as the given shop."""
    resp = client.post("/login", data={"phone": phone, "password": "test-password"})
    assert resp.status_code == 302


def test_dashboard_kpis_top_debtors_and_monthly_summary(
    app: Flask, client: FlaskClient
) -> None:
    """Verify dashboard totals, dues/overdue counts, top 5 debtors, and monthly summary."""
    shop_a = make_shop(phone="919876500030", name="Primary Mart")
    shop_b = make_shop(phone="919876500031", name="Other Mart")
    today = today_ist()

    # 6 active customers with positive balances + 1 settled + 1 soft-deleted
    custs = [Customer(shop_id=shop_a.id, name=f"Debtor {i}") for i in range(1, 7)]
    settled = Customer(shop_id=shop_a.id, name="Settled Sam")
    deleted = Customer(shop_id=shop_a.id, name="Deleted Dan", is_active=False)
    other_cust = Customer(shop_id=shop_b.id, name="Shop B Customer")
    db.session.add_all([*custs, settled, deleted, other_cust])
    db.session.flush()

    amounts = [100, 200, 300, 400, 500, 600]
    for idx, (cust, amt) in enumerate(zip(custs, amounts, strict=True)):
        # Make Debtor 5 and Debtor 6 overdue (> 30 days old).
        age = 40 if idx >= 4 else 5
        db.session.add(
            Entry(
                shop_id=shop_a.id,
                customer_id=cust.id,
                entry_type="credit",
                amount=Decimal(f"{amt}.00"),
                entry_date=today - timedelta(days=age),
            )
        )

    db.session.add_all(
        [
            Entry(
                shop_id=shop_a.id,
                customer_id=settled.id,
                entry_type="credit",
                amount=Decimal("250.00"),
                entry_date=today - timedelta(days=10),
            ),
            Entry(
                shop_id=shop_a.id,
                customer_id=settled.id,
                entry_type="payment",
                amount=Decimal("250.00"),
                entry_date=today - timedelta(days=2),
            ),
            Entry(
                shop_id=shop_a.id,
                customer_id=deleted.id,
                entry_type="credit",
                amount=Decimal("900.00"),
                entry_date=today - timedelta(days=50),
            ),
            Entry(
                shop_id=shop_b.id,
                customer_id=other_cust.id,
                entry_type="credit",
                amount=Decimal("9999.00"),
                entry_date=today - timedelta(days=3),
            ),
        ]
    )
    db.session.commit()

    summary = monthly_summary(shop_a.id)
    assert summary[today.strftime("%Y-%m")]["payment"] == 250.0
    assert sum(m["credit"] for m in summary.values()) == 3250.0

    _login_shop(client, shop_a.phone)
    html = client.get("/").get_data(as_text=True)

    # Total SUM(SIGNED) for shop_a: 100+200+300+400+500+600 + 250 - 250 + 900 = 3000.00
    assert "Rs. 3000.00" in html
    assert '<div class="fs-4 fw-bold">6</div>' in html
    assert '<div class="fs-4 fw-bold text-danger">2</div>' in html
    assert "Debtor 6" in html
    assert "Debtor 2" in html
    assert "Debtor 1" not in html
    assert "Shop B Customer" not in html
    assert "Rs. 9999.00" not in html


def test_export_csv_filters_shop_and_neutralizes_formula_injection(
    app: Flask, client: FlaskClient
) -> None:
    """Verify CSV export scopes by shop_id and prefixes formula-like cells with '."""
    shop_a = make_shop(phone="919876500032", name="CSV Shop A")
    shop_b = make_shop(phone="919876500033", name="CSV Shop B")
    today = today_ist()

    cust_a = Customer(shop_id=shop_a.id, name="=1+1")
    cust_b = Customer(shop_id=shop_b.id, name="Private Shop B")
    db.session.add_all([cust_a, cust_b])
    db.session.flush()

    db.session.add_all(
        [
            Entry(
                shop_id=shop_a.id,
                customer_id=cust_a.id,
                entry_type="credit",
                amount=Decimal("120.00"),
                entry_date=today,
                note="+cmd",
            ),
            Entry(
                shop_id=shop_a.id,
                customer_id=cust_a.id,
                entry_type="payment",
                amount=Decimal("20.00"),
                entry_date=today,
                mode="cash",
                note="-cmd",
            ),
            Entry(
                shop_id=shop_a.id,
                customer_id=cust_a.id,
                entry_type="credit",
                amount=Decimal("50.00"),
                entry_date=today,
                note="@SUM(A1:A2)",
            ),
            Entry(
                shop_id=shop_b.id,
                customer_id=cust_b.id,
                entry_type="credit",
                amount=Decimal("500.00"),
                entry_date=today,
                note="Secret B",
            ),
        ]
    )
    db.session.commit()

    _login_shop(client, shop_a.phone)
    resp = client.get("/export/entries.csv")

    assert resp.status_code == 200
    assert resp.mimetype == "text/csv"
    assert "smartkhata_entries.csv" in resp.headers["Content-Disposition"]

    csv_text = resp.get_data(as_text=True)
    assert "Private Shop B" not in csv_text
    assert "Secret B" not in csv_text

    parsed_rows = list(csv.reader(io.StringIO(csv_text)))
    assert parsed_rows[0] == ["date", "customer", "type", "amount", "mode", "note"]
    assert len(parsed_rows) == 4
    assert parsed_rows[1][1] == "'=1+1"
    assert parsed_rows[1][5] == "'+cmd"
    assert parsed_rows[2][5] == "'-cmd"
    assert parsed_rows[3][5] == "'@SUM(A1:A2)"


def test_customer_statement_escapes_name_and_shows_running_balance(
    app: Flask, client: FlaskClient
) -> None:
    """Verify printable statement escapes HTML and displays running balance totals."""
    shop = make_shop(phone="919876500034", name="Print Mart")
    payload = "<script>alert(9)</script>"
    customer = Customer(shop_id=shop.id, name=payload, phone="919876599999")
    db.session.add(customer)
    db.session.flush()

    today = today_ist()
    db.session.add_all(
        [
            Entry(
                shop_id=shop.id,
                customer_id=customer.id,
                entry_type="credit",
                amount=Decimal("300.00"),
                entry_date=today - timedelta(days=1),
            ),
            Entry(
                shop_id=shop.id,
                customer_id=customer.id,
                entry_type="payment",
                amount=Decimal("125.00"),
                entry_date=today,
                mode="upi",
            ),
        ]
    )
    db.session.commit()

    _login_shop(client, shop.phone)
    resp = client.get(f"/customers/{customer.id}/statement")
    html = resp.get_data(as_text=True)

    assert resp.status_code == 200
    assert "&lt;script&gt;alert(9)&lt;/script&gt;" in html
    assert payload not in html
    assert "Rs. 300.00" in html
    assert "Rs. 125.00" in html
    assert "Rs. 175.00" in html


def test_customer_detail_pagination_keeps_full_balance(
    app: Flask, client: FlaskClient
) -> None:
    """Verify 55 entries paginate 50 on page 1 and 5 on page 2 while balance totals all 55."""
    shop = make_shop(phone="919876500035", name="Paging Mart")
    customer = Customer(shop_id=shop.id, name="Busy Buyer")
    db.session.add(customer)
    db.session.flush()

    today = today_ist()
    db.session.add_all(
        [
            Entry(
                shop_id=shop.id,
                customer_id=customer.id,
                entry_type="credit",
                amount=Decimal("10.00"),
                entry_date=today,
                note=f"Item {idx:02d}",
            )
            for idx in range(1, 56)
        ]
    )
    db.session.commit()

    _login_shop(client, shop.phone)

    page1_html = client.get(f"/customers/{customer.id}?page=1").get_data(as_text=True)
    page2_html = client.get(f"/customers/{customer.id}?page=2").get_data(as_text=True)

    assert page1_html.count("<tr>") == 51  # 1 header row + 50 entry rows
    assert page2_html.count("<tr>") == 6   # 1 header row + 5 entry rows
    assert "Rs. 550.00" in page1_html
    assert "Rs. 550.00" in page2_html
