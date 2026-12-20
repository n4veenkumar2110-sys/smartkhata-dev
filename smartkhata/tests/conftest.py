"""Pytest fixtures and test helpers for SmartKhata."""

from collections.abc import Iterator

import pytest
from flask import Flask
from flask.testing import FlaskClient
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import Shop
from app.services import reminders


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> Iterator[Flask]:
    """Provide an isolated Flask app backed by an in-memory SQLite database."""
    # Keep GEMINI_API_KEY blank during tests so load_dotenv() never enables live API calls.
    monkeypatch.setenv("GEMINI_API_KEY", "")
    reminders._cache.clear()

    flask_app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "RATELIMIT_ENABLED": False,
        }
    )

    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    """Provide a Flask test client bound to the test app."""
    return app.test_client()


def make_shop(
    phone: str = "919000000101",
    name: str = "Test Shop",
    owner_name: str = "Test Owner",
) -> Shop:
    """Create, persist, and return a Shop record for tests."""
    shop = Shop(
        name=name,
        owner_name=owner_name,
        phone=phone,
        password_hash=generate_password_hash("test-password"),
    )
    db.session.add(shop)
    db.session.commit()
    return shop
