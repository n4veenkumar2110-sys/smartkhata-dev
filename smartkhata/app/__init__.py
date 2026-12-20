"""Application factory and extension registry for SmartKhata."""

import os
from collections.abc import Mapping
from typing import Any

import click
from dotenv import load_dotenv
from flask import Flask, Response, render_template, session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

from app.services.i18n import translate

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address, default_limits=["300 per hour"])


def database_url() -> str:
    """Return the SQLAlchemy database URI normalized for psycopg v3."""
    url = (os.environ.get("DATABASE_URL") or "sqlite:///dev.db").strip()
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def create_app(test_config: Mapping[str, Any] | None = None) -> Flask:
    """Create and configure the SmartKhata Flask application."""
    # Load local .env values without overriding existing OS environment variables.
    load_dotenv()

    app = Flask(__name__)

    app_env = os.environ.get("APP_ENV", "development").strip().lower()
    production = app_env == "production"
    secret_key = os.environ.get("SECRET_KEY")

    # Fail fast in production so sessions cannot fall back to a placeholder key.
    if production and not secret_key:
        raise RuntimeError("SECRET_KEY must be set when APP_ENV is 'production'.")

    app.config.from_mapping(
        SECRET_KEY=secret_key or "dev-insecure-key",
        SQLALCHEMY_DATABASE_URI=database_url(),
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True, "pool_recycle": 280},
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=production,
        MAX_CONTENT_LENGTH=64 * 1024,
    )

    # Apply test overrides before initializing extensions so tests control DB and CSRF.
    if test_config is not None:
        app.config.from_mapping(test_config)

    db.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"

    from app import auth, main

    app.register_blueprint(main.bp)
    app.register_blueprint(auth.bp)

    @app.context_processor
    def inject_i18n() -> dict[str, Any]:
        """Inject translation helper t() and active ui_lang into all templates."""
        lang = session.get("ui_lang", "en")
        return {
            "t": lambda key: translate(key, lang),
            "ui_lang": lang,
        }

    @app.cli.command("init-db")
    def init_db_command() -> None:
        """Create all configured database tables."""
        # Import models inside the command so SQLAlchemy metadata is populated.
        from app import models  # noqa: F401

        db.create_all()
        click.echo("Initialized database tables.")

    @app.errorhandler(404)
    def not_found_error(_error: Exception) -> tuple[str, int]:
        """Render a friendly 404 page without exposing internal details."""
        return render_template("404.html"), 404

    @app.errorhandler(500)
    def internal_error(_error: Exception) -> tuple[str, int]:
        """Roll back any failed DB session and render a safe 500 error page."""
        db.session.rollback()
        return render_template("500.html"), 500

    @app.after_request
    def add_security_headers(response: Response) -> Response:
        """Attach baseline HTTP security headers to every response."""
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    return app
