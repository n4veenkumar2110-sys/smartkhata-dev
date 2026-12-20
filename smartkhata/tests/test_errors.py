"""Tests for custom 404 and 500 error handlers without traceback leakage."""

from flask.testing import FlaskClient

from app import create_app, db


def test_unknown_url_returns_404_without_traceback(client: FlaskClient) -> None:
    """Verify visiting a nonexistent URL renders the friendly 404 template."""
    resp = client.get("/nonexistent-page-check")
    html = resp.get_data(as_text=True)

    assert resp.status_code == 404
    assert "Page not found" in html
    assert "Traceback" not in html


def test_unhandled_exception_returns_500_without_leaking_details() -> None:
    """Verify unhandled exceptions return 500, roll back, and hide tracebacks."""
    err_app = create_app(
        {
            "TESTING": False,
            "PROPAGATE_EXCEPTIONS": False,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "RATELIMIT_ENABLED": False,
        }
    )

    @err_app.get("/trigger-500-test")
    def _boom() -> str:
        raise RuntimeError("sensitive-internal-stack-marker")

    with err_app.app_context():
        db.create_all()
        client = err_app.test_client()
        resp = client.get("/trigger-500-test")
        html = resp.get_data(as_text=True)

        assert resp.status_code == 500
        assert "Something went wrong" in html
        assert "Traceback" not in html
        assert "sensitive-internal-stack-marker" not in html

        db.session.remove()
        db.drop_all()
