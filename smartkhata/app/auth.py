"""Authentication routes and user loader for SmartKhata."""

from flask import (
    Blueprint,
    Response,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from app import db, limiter, login_manager
from app.models import Shop, log_audit
from app.utils import normalize_phone

bp = Blueprint("auth", __name__)


@login_manager.user_loader
def load_shop(shop_id: str) -> Shop | None:
    """Load the authenticated Shop record for Flask-Login sessions."""
    try:
        return db.session.get(Shop, int(shop_id))
    except (TypeError, ValueError):
        return None


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def register() -> str | Response:
    """Register a new shop account and sign the owner in."""
    if request.method == "POST":
        shop_name = (request.form.get("shop_name") or "").strip()
        owner_name = (request.form.get("owner_name") or "").strip()
        phone = normalize_phone(request.form.get("phone"))
        password = request.form.get("password") or ""

        if not shop_name or not owner_name:
            flash("Shop name and owner name are required.")
            return render_template("register.html")

        if phone is None:
            flash("Enter a valid 10-digit Indian mobile number.")
            return render_template("register.html")

        if len(password) < 8:
            flash("Password must be at least 8 characters long.")
            return render_template("register.html")

        existing = db.session.execute(
            db.select(Shop).filter_by(phone=phone)
        ).scalar_one_or_none()
        if existing is not None:
            flash("A shop with this phone number is already registered.")
            return render_template("register.html")

        shop = Shop(
            name=shop_name,
            owner_name=owner_name,
            phone=phone,
            password_hash=generate_password_hash(password),
        )
        db.session.add(shop)
        db.session.commit()
        log_audit(shop.id, "register", target=f"shop:{shop.id}", ip_address=request.remote_addr)
        login_user(shop)
        return redirect(url_for("main.dashboard"))

    return render_template("register.html")


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def login() -> str | Response:
    """Authenticate an existing shop owner with phone and password."""
    if request.method == "POST":
        phone = normalize_phone(request.form.get("phone"))
        password = request.form.get("password") or ""
        shop = (
            db.session.execute(db.select(Shop).filter_by(phone=phone)).scalar_one_or_none()
            if phone is not None
            else None
        )

        # Return the exact same message for unknown phone and bad password to block enumeration.
        if shop is None or not check_password_hash(shop.password_hash, password):
            flash("Wrong phone number or password.")
            return render_template("login.html")

        login_user(shop)
        log_audit(
            shop.id,
            "login_success",
            target=f"shop:{shop.id}",
            ip_address=request.remote_addr,
        )
        return redirect(url_for("main.dashboard"))

    return render_template("login.html")


@bp.post("/logout")
@login_required
def logout() -> Response:
    """End the current shop session and redirect to login."""
    logout_user()
    return redirect(url_for("auth.login"))
