"""Smoke tests for the Week 3 protected root route."""

from urllib.parse import urlparse

from flask.testing import FlaskClient


def test_root_requires_login_redirect(client: FlaskClient) -> None:
    """Verify unauthenticated GET / redirects to /login with HTTP 302."""
    response = client.get("/")

    assert response.status_code == 302
    assert urlparse(response.headers["Location"]).path == "/login"
