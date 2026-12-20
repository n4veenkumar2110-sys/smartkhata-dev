"""WSGI entry point exposing the SmartKhata Flask application instance."""

from app import create_app

# Expose a top-level `app` object for `flask --app wsgi run` and WSGI servers.
app = create_app()
