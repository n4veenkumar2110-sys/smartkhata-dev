"""Unit and integration tests for reminder templates, WhatsApp links, and privacy guards."""

import logging
import sys
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import db
from app.models import Customer, Entry, Reminder
from app.services import reminders
from app.utils import today_ist
from tests.conftest import make_shop


@pytest.fixture(autouse=True)
def _reset_reminder_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Clear reminder cache, counters, and GEMINI_API_KEY before and after each test."""
    monkeypatch.setenv("GEMINI_API_KEY", "")
    reminders._cache.clear()
    for key in reminders.STATS:
        reminders.STATS[key] = 0
    yield
    reminders._cache.clear()


def _login_shop(client: FlaskClient, phone: str) -> None:
    """Authenticate the test client as the given shop."""
    resp = client.post("/login", data={"phone": phone, "password": "test-password"})
    assert resp.status_code == 302


def test_valid_mock_ai_template_is_used_and_cached() -> None:
    """Verify valid ask() output is accepted with used_ai=True."""
    custom = "Hi {NAME}, please pay Rs. {AMOUNT} at {SHOP}."
    template, used_ai = reminders.get_template(
        "en",
        "polite",
        ask=lambda _lang, _tone: custom,
        today=date(2026, 6, 1),
    )

    assert used_ai is True
    assert template == custom


def test_missing_placeholder_and_url_fall_back_to_static_template() -> None:
    """Verify templates missing placeholders or containing links fall back safely."""
    bad_placeholder = "Hi {NAME}, pay Rs. {AMOUNT} soon."
    tmpl1, used1 = reminders.get_template(
        "en",
        "polite",
        ask=lambda _l, _t: bad_placeholder,
        today=date(2026, 6, 2),
    )
    assert used1 is False
    assert tmpl1 == reminders.FALLBACK[("en", "polite")]

    reminders._cache.clear()
    with_link = "Hi {NAME}, pay Rs. {AMOUNT} at {SHOP} via https://evil.example"
    tmpl2, used2 = reminders.get_template(
        "ta",
        "firm",
        ask=lambda _l, _t: with_link,
        today=date(2026, 6, 2),
    )
    assert used2 is False
    assert tmpl2 == reminders.FALLBACK[("ta", "firm")]


def test_ask_error_and_timeout_fall_back_cleanly() -> None:
    """Verify ask() exceptions and timeouts fall back to static template."""
    def _boom(_lang: str, _tone: str) -> str:
        raise RuntimeError("API failure")

    tmpl_err, used_err = reminders.get_template(
        "en",
        "firm",
        ask=_boom,
        today=date(2026, 6, 3),
    )
    assert used_err is False
    assert tmpl_err == reminders.FALLBACK[("en", "firm")]

    reminders._cache.clear()

    def _slow(_lang: str, _tone: str) -> str:
        time.sleep(0.25)
        return "Hi {NAME}, pay Rs. {AMOUNT} to {SHOP}."

    tmpl_to, used_to = reminders.get_template(
        "ta",
        "polite",
        ask=_slow,
        timeout=0.05,
        today=date(2026, 6, 3),
    )
    assert used_to is False
    assert tmpl_to == reminders.FALLBACK[("ta", "polite")]


def test_fill_template_and_build_wa_link() -> None:
    """Verify amount formatting (1,250) and wa.me URL encoding."""
    msg = reminders.fill_template(
        reminders.FALLBACK[("en", "polite")],
        "Raju",
        Decimal("1250.00"),
        "Kaveri Mart",
    )
    assert "Rs. 1,250" in msg
    assert "Raju" in msg
    assert "Kaveri Mart" in msg

    link = reminders.build_wa_link("919876543210", msg)
    assert link.startswith("https://wa.me/919876543210?text=")
    assert "Raju" in link


def test_remind_route_blocks_missing_consent_phone_or_zero_balance(
    app: Flask, client: FlaskClient
) -> None:
    """Verify remind route blocks customers lacking consent, phone, or positive dues."""
    shop = make_shop(phone="919876500040", name="Guard Shop")
    today = today_ist()

    no_consent = Customer(
        shop_id=shop.id,
        name="No Consent",
        phone="919876500101",
        consent_messaging=False,
    )
    no_phone = Customer(
        shop_id=shop.id,
        name="No Phone",
        phone=None,
        consent_messaging=True,
    )
    zero_bal = Customer(
        shop_id=shop.id,
        name="Zero Balance",
        phone="919876500102",
        consent_messaging=True,
    )
    db.session.add_all([no_consent, no_phone, zero_bal])
    db.session.flush()

    db.session.add(
        Entry(
            shop_id=shop.id,
            customer_id=no_consent.id,
            entry_type="credit",
            amount=Decimal("200.00"),
            entry_date=today,
        )
    )
    db.session.add(
        Entry(
            shop_id=shop.id,
            customer_id=no_phone.id,
            entry_type="credit",
            amount=Decimal("200.00"),
            entry_date=today,
        )
    )
    db.session.commit()

    _login_shop(client, shop.phone)

    for cust in (no_consent, no_phone, zero_bal):
        resp = client.post(
            f"/customers/{cust.id}/remind",
            data={"language": "en", "tone": "polite"},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert db.session.query(Reminder).filter_by(customer_id=cust.id).count() == 0


def test_remind_route_success_cooldown_and_no_pii_logging(
    app: Flask, client: FlaskClient, caplog: pytest.LogCaptureFixture
) -> None:
    """Verify valid remind redirects to wa.me, enforces 3-day cooldown, and never logs phone."""
    shop = make_shop(phone="919876500041", name="Remind Shop")
    customer = Customer(
        shop_id=shop.id,
        name="Ganesh Babu",
        phone="919876543210",
        consent_messaging=True,
    )
    db.session.add(customer)
    db.session.flush()
    db.session.add(
        Entry(
            shop_id=shop.id,
            customer_id=customer.id,
            entry_type="credit",
            amount=Decimal("1250.00"),
            entry_date=today_ist(),
        )
    )
    db.session.commit()

    _login_shop(client, shop.phone)

    with caplog.at_level(logging.DEBUG):
        resp = client.post(
            f"/customers/{customer.id}/remind",
            data={"language": "en", "tone": "polite"},
        )

    assert resp.status_code == 302
    assert resp.headers["Location"].startswith("https://wa.me/919876543210?text=")
    assert "919876543210" not in caplog.text

    logged = db.session.execute(
        db.select(Reminder).filter_by(customer_id=customer.id, shop_id=shop.id)
    ).scalar_one()
    assert logged.used_ai is False
    assert logged.amount_at_send == Decimal("1250.00")
    assert logged.language == "en"
    assert logged.tone == "polite"

    # Second reminder within 3 days must be blocked.
    second = client.post(
        f"/customers/{customer.id}/remind",
        data={"language": "ta", "tone": "firm"},
        follow_redirects=True,
    )
    assert second.status_code == 200
    assert "last 3 days" in second.get_data(as_text=True)
    assert db.session.query(Reminder).filter_by(customer_id=customer.id).count() == 1

    # After 3+ days have passed, a new reminder is allowed again.
    logged.sent_at = datetime.now(UTC) - timedelta(days=4)
    db.session.commit()
    third = client.post(
        f"/customers/{customer.id}/remind",
        data={"language": "ta", "tone": "firm"},
    )
    assert third.status_code == 302
    assert db.session.query(Reminder).filter_by(customer_id=customer.id).count() == 2


def test_ask_gemini_returns_none_when_key_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify ask_gemini short-circuits to None when GEMINI_API_KEY is unset."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert reminders.ask_gemini("en", "polite") is None


def test_ask_gemini_prompt_contains_only_placeholders_never_pii(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify the prompt sent to Gemini uses placeholders and excludes any PII."""
    captured: dict[str, str] = {}

    class _FakeModels:
        def generate_content(self, *, model: str, contents: str) -> SimpleNamespace:
            captured["model"] = model
            captured["contents"] = contents
            return SimpleNamespace(text="Hello {NAME}, Rs. {AMOUNT} is due at {SHOP}.")

    class _FakeClient:
        def __init__(self, *, api_key: str) -> None:
            captured["api_key"] = api_key
            self.models = _FakeModels()

    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.setitem(sys.modules, "google.genai", SimpleNamespace(Client=_FakeClient))

    import google

    monkeypatch.setattr(google, "genai", sys.modules["google.genai"], raising=False)

    template, used_ai = reminders.get_template("ta", "firm", today=date(2026, 7, 1))

    assert used_ai is True
    assert template == "Hello {NAME}, Rs. {AMOUNT} is due at {SHOP}."
    assert captured["model"] == "gemini-2.5-flash"

    prompt = captured["contents"]
    for token in ("{NAME}", "{AMOUNT}", "{SHOP}", "Tamil", "firm"):
        assert token in prompt
    for forbidden in ("919876543210", "Ganesh", "1250"):
        assert forbidden not in prompt


def test_get_template_cache_hit_calls_ask_once_and_counts_cache_hit() -> None:
    """Verify repeated get_template calls on the same day reuse cache and count hits."""
    calls = 0

    def _mock_ask(_lang: str, _tone: str) -> str:
        nonlocal calls
        calls += 1
        return "Hi {NAME}, Rs. {AMOUNT} is pending at {SHOP}."

    day = date(2026, 7, 2)
    first = reminders.get_template("en", "polite", ask=_mock_ask, today=day)
    second = reminders.get_template("en", "polite", ask=_mock_ask, today=day)

    assert first == second
    assert calls == 1
    assert reminders.STATS["ai_hits"] == 1
    assert reminders.STATS["cache_hits"] == 1


def test_fallback_increments_counter_on_missing_key_error_and_invalid_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify missing key, ask exceptions, and invalid templates increment fallback counter."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    tmpl1, used1 = reminders.get_template("en", "polite", today=date(2026, 7, 3))
    assert used1 is False
    assert tmpl1 == reminders.FALLBACK[("en", "polite")]

    reminders._cache.clear()
    tmpl2, used2 = reminders.get_template(
        "en",
        "firm",
        ask=lambda _l, _t: (_ for _ in ()).throw(RuntimeError("boom")),
        today=date(2026, 7, 3),
    )
    assert used2 is False
    assert tmpl2 == reminders.FALLBACK[("en", "firm")]

    reminders._cache.clear()
    tmpl3, used3 = reminders.get_template(
        "ta",
        "polite",
        ask=lambda _l, _t: "No placeholders here",
        today=date(2026, 7, 3),
    )
    assert used3 is False
    assert tmpl3 == reminders.FALLBACK[("ta", "polite")]
    assert reminders.STATS["fallbacks"] == 3
