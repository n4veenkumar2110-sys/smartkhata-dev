"""Authentication, session, rate-limiting, and CSRF tests."""

from urllib.parse import urlparse

from flask import Flask
from flask.testing import FlaskClient
from werkzeug.security import check_password_hash, generate_password_hash

from app import create_app, db
from app.models import Shop
from tests.conftest import make_shop


def test_register_valid_shop_hashes_password_and_redirects(
    app: Flask, client: FlaskClient
) -> None:
    """Verify valid registration hashes the password, logs in, and redirects to /."""
    response = client.post(
        "/register",
        data={
            "shop_name": "  Kaveri Mart  ",
            "owner_name": "  Naveen  ",
            "phone": "9876543210",
            "password": "strongpass1",
        },
    )

    assert response.status_code == 302
    assert urlparse(response.headers["Location"]).path == "/"

    shop = db.session.execute(
        db.select(Shop).filter_by(phone="919876543210")
    ).scalar_one()
    assert shop.name == "Kaveri Mart"
    assert shop.owner_name == "Naveen"
    assert shop.password_hash != "strongpass1"
    assert check_password_hash(shop.password_hash, "strongpass1")

    dash_response = client.get("/")
    assert dash_response.status_code == 200
    assert "Kaveri Mart" in dash_response.get_data(as_text=True)


def test_register_rejects_duplicate_phone_and_short_password(
    app: Flask, client: FlaskClient
) -> None:
    """Verify registration blocks duplicate phone numbers and passwords under 8 chars."""
    make_shop(phone="919876543211", name="Existing Shop")

    dup_resp = client.post(
        "/register",
        data={
            "shop_name": "Another Shop",
            "owner_name": "Ravi",
            "phone": "9876543211",
            "password": "validpass1",
        },
    )
    assert dup_resp.status_code == 200
    assert "already registered" in dup_resp.get_data(as_text=True)
    assert db.session.query(Shop).filter_by(phone="919876543211").count() == 1

    short_resp = client.post(
        "/register",
        data={
            "shop_name": "Short Pass Shop",
            "owner_name": "Ravi",
            "phone": "9876543212",
            "password": "short1",
        },
    )
    assert short_resp.status_code == 200
    assert "at least 8 characters" in short_resp.get_data(as_text=True)
    assert db.session.query(Shop).filter_by(phone="919876543212").count() == 0


def test_login_wrong_password_and_unknown_phone_produce_identical_error(
    app: Flask, client: FlaskClient
) -> None:
    """Verify login renders the exact same generic error for unknown phone and bad password."""
    shop = Shop(
        name="Test Mart",
        owner_name="Owner",
        phone="919876543213",
        password_hash=generate_password_hash("correctpass1"),
    )
    db.session.add(shop)
    db.session.commit()

    wrong_pw_resp = client.post(
        "/login",
        data={"phone": "9876543213", "password": "wrongpassword"},
    )
    unknown_phone_resp = client.post(
        "/login",
        data={"phone": "9876599999", "password": "wrongpassword"},
    )

    wrong_pw_html = wrong_pw_resp.get_data(as_text=True)
    unknown_phone_html = unknown_phone_resp.get_data(as_text=True)

    assert "Wrong phone number or password." in wrong_pw_html
    assert wrong_pw_html == unknown_phone_html


def test_root_redirects_to_login_when_logged_out(client: FlaskClient) -> None:
    """Verify unauthenticated GET / redirects with 302 to /login."""
    response = client.get("/")

    assert response.status_code == 302
    assert urlparse(response.headers["Location"]).path == "/login"


def test_logout_clears_session(app: Flask, client: FlaskClient) -> None:
    """Verify POST /logout ends the user session and blocks subsequent dashboard access."""
    client.post(
        "/register",
        data={
            "shop_name": "Logout Mart",
            "owner_name": "Owner",
            "phone": "9876543214",
            "password": "strongpass1",
        },
    )
    assert client.get("/").status_code == 200

    logout_resp = client.post("/logout")
    assert logout_resp.status_code == 302
    assert urlparse(logout_resp.headers["Location"]).path == "/login"

    after_logout = client.get("/")
    assert after_logout.status_code == 302
    assert urlparse(after_logout.headers["Location"]).path == "/login"


def test_login_rate_limit_returns_429_on_sixth_attempt() -> None:
    """Verify the 6th rapid failed POST /login returns HTTP 429 when rate limiting is enabled."""
    limited_app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "RATELIMIT_ENABLED": True,
        }
    )

    with limited_app.app_context():
        db.create_all()
        client = limited_app.test_client()
        env = {"REMOTE_ADDR": "10.0.0.42"}

        for _ in range(5):
            resp = client.post(
                "/login",
                data={"phone": "9876543215", "password": "badpassword"},
                environ_base=env,
            )
            assert resp.status_code == 200

        sixth = client.post(
            "/login",
            data={"phone": "9876543215", "password": "badpassword"},
            environ_base=env,
        )
        assert sixth.status_code == 429

        db.session.remove()
        db.drop_all()


def test_login_without_csrf_token_returns_400() -> None:
    """Verify POST /login without a CSRF token returns HTTP 400 when CSRF is enabled."""
    csrf_app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": True,
            "RATELIMIT_ENABLED": False,
        }
    )

    with csrf_app.app_context():
        db.create_all()
        client = csrf_app.test_client()

        resp = client.post(
            "/login",
            data={"phone": "9876543216", "password": "badpassword"},
        )
        assert resp.status_code == 400

        db.session.remove()
        db.drop_all()
