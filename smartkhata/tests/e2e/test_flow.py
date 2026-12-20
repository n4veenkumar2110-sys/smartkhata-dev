"""Headless Playwright end-to-end browser tests for core SmartKhata journeys."""

import os
import threading
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, Route, expect
from werkzeug.serving import make_server

from app import create_app, db


@pytest.fixture(scope="module")
def server_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """Run an isolated local Flask server or return SMARTKHATA_E2E_URL if set."""
    external = (os.environ.get("SMARTKHATA_E2E_URL") or "").strip().rstrip("/")
    if external:
        yield external
        return

    prev_key = os.environ.get("GEMINI_API_KEY")
    os.environ["GEMINI_API_KEY"] = ""
    db_path = tmp_path_factory.mktemp("e2e") / "e2e.db"

    e2e_app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}",
            "WTF_CSRF_ENABLED": True,
            "RATELIMIT_ENABLED": False,
        }
    )
    with e2e_app.app_context():
        db.create_all()

    server = make_server("127.0.0.1", 0, e2e_app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        with e2e_app.app_context():
            db.session.remove()
            db.drop_all()
        if prev_key is None:
            os.environ.pop("GEMINI_API_KEY", None)
        else:
            os.environ["GEMINI_API_KEY"] = prev_key


def _login_shop(page: Page, server_url: str, phone: str, password: str) -> None:
    """Sign in to SmartKhata through the browser login form."""
    page.goto(f"{server_url}/login")
    page.fill('input[name="phone"]', phone)
    page.fill('input[name="password"]', password)
    page.click('button[type="submit"]')
    expect(page).to_have_url(f"{server_url}/")


def test_register_add_customer_credit_payment_balance(page: Page, server_url: str) -> None:
    """Journey 1: Register shop, add Ravi, record credit 450 and payment 200 -> 250."""
    page.goto(f"{server_url}/register")
    page.fill('input[name="shop_name"]', "E2E Kirana")
    page.fill('input[name="owner_name"]', "Naveen")
    page.fill('input[name="phone"]', "9876543210")
    page.fill('input[name="password"]', "TestPass123")
    page.click('button[type="submit"]')
    expect(page).to_have_url(f"{server_url}/")

    page.goto(f"{server_url}/customers")
    page.fill('input[name="name"]', "Ravi")
    page.fill('input[name="phone"]', "9876500001")
    page.check('input[name="consent"]')
    page.click('button:has-text("Save Customer")')
    expect(page.locator("h1")).to_contain_text("Ravi")

    page.select_option('select[name="entry_type"]', "credit")
    page.fill('input[name="amount"]', "450")
    page.click('button:has-text("Save entry")')
    expect(page.locator("#balance")).to_contain_text("450")

    page.select_option('select[name="entry_type"]', "payment")
    page.fill('input[name="amount"]', "200")
    page.click('button:has-text("Save entry")')
    expect(page.locator("#balance")).to_contain_text("250")


def test_dashboard_search_and_statement(page: Page, server_url: str) -> None:
    """Journey 2: Verify Dashboard KPI/debtor, search Ravi, and view Printable Statement."""
    _login_shop(page, server_url, "9876543210", "TestPass123")

    expect(page.locator("body")).to_contain_text("250")
    expect(page.locator("body")).to_contain_text("Ravi")

    page.goto(f"{server_url}/customers")
    page.fill('input[name="q"]', "Ravi")
    page.click('button:has-text("Search")')
    expect(page.locator("table")).to_contain_text("Ravi")

    page.click('a:has-text("Ravi")')
    page.click('a:has-text("Printable Statement")')
    expect(page.locator("body")).to_contain_text("Ravi")
    expect(page.locator("body")).to_contain_text("250")


def test_reminder_wa_link_and_shop_isolation(page: Page, server_url: str) -> None:
    """Journey 3: Intercept wa.me reminder link, then confirm second shop gets 404."""
    _login_shop(page, server_url, "9876543210", "TestPass123")

    page.goto(f"{server_url}/customers")
    page.click('a:has-text("Ravi")')

    intercepted_urls: list[str] = []

    def _intercept_wa(route: Route) -> None:
        intercepted_urls.append(route.request.url)
        route.fulfill(status=200, content_type="text/plain", body="wa intercepted")

    def _capture_remind_redirect(route: Route) -> None:
        resp = route.fetch(max_redirects=0)
        location = resp.headers.get("location", "")
        if location.startswith("https://wa.me/"):
            intercepted_urls.append(location)
            route.fulfill(status=200, content_type="text/plain", body="wa intercepted")
            return
        route.fulfill(response=resp)

    # Intercept both direct wa.me navigations and server-side 302 redirects offline.
    page.route("https://wa.me/**", _intercept_wa)
    page.route("**/customers/*/remind", _capture_remind_redirect)
    page.click('button:has-text("Send reminder")')
    page.unroute("**/customers/*/remind", _capture_remind_redirect)
    page.unroute("https://wa.me/**", _intercept_wa)

    assert len(intercepted_urls) == 1
    assert intercepted_urls[0].startswith("https://wa.me/919876500001?text=")

    page.goto(f"{server_url}/")
    page.click('button:has-text("Logout")')

    page.goto(f"{server_url}/register")
    page.fill('input[name="shop_name"]', "Second Shop")
    page.fill('input[name="owner_name"]', "Sita")
    page.fill('input[name="phone"]', "9876543211")
    page.fill('input[name="password"]', "TestPass123")
    page.click('button[type="submit"]')
    expect(page).to_have_url(f"{server_url}/")

    response = page.goto(f"{server_url}/customers/1")
    assert response is not None
    assert response.status == 404
