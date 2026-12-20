"""Core dashboard, customer, ledger, and reporting routes for SmartKhata."""

import csv
import io
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from flask import (
    Blueprint,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import case, func

from app import db, limiter
from app.models import Customer, Entry, Reminder, RiskScore, log_audit
from app.services import reminders
from app.services.ledger import allocate_fifo, is_customer_overdue
from app.services.risk import score_customer
from app.utils import normalize_phone, parse_amount, parse_date, today_ist

bp = Blueprint("main", __name__)

SIGNED = case((Entry.entry_type == "credit", Entry.amount), else_=-Entry.amount)
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def own_customer_or_404(customer_id: int) -> Customer:
    """Return an active customer belonging to current_user or abort with 404."""
    # Return 404 (not 403) so other shops cannot probe whether an ID exists.
    customer = Customer.query.filter_by(
        id=customer_id,
        shop_id=current_user.id,
        is_active=True,
    ).first()
    if customer is None:
        abort(404)
    return customer


def _active_customers(query_text: str = "") -> list[Customer]:
    """Fetch active customers owned by current_user, optionally filtered by name."""
    stmt = Customer.query.filter_by(shop_id=current_user.id, is_active=True)
    if query_text:
        stmt = stmt.filter(Customer.name.ilike(f"%{query_text}%"))
    return stmt.order_by(Customer.name).all()


def _parse_customer_form() -> tuple[str, str | None, str | None, bool] | None:
    """Validate and normalize customer create/edit form inputs."""
    name = (request.form.get("name") or "").strip()
    if not name:
        flash("Customer name is required.")
        return None
    if len(name) > 120:
        flash("Customer name must be 120 characters or fewer.")
        return None

    raw_phone = (request.form.get("phone") or "").strip()
    if raw_phone:
        phone = normalize_phone(raw_phone)
        if phone is None:
            flash("Enter a valid 10-digit Indian mobile number or leave phone blank.")
            return None
    else:
        phone = None

    notes = (request.form.get("notes") or "").strip() or None
    consent = bool(request.form.get("consent"))
    return name, phone, notes, consent


def _safe_csv(value: str) -> str:
    """Prefix spreadsheet formula triggers so exported CSV cells stay inert."""
    if value[:1] in _FORMULA_PREFIXES:
        return f"'{value}"
    return value


def balance_of(customer_id: int) -> Decimal:
    """Return the net ledger balance for an owned customer."""
    raw_total = db.session.execute(
        db.select(func.coalesce(func.sum(SIGNED), 0)).where(
            Entry.customer_id == customer_id,
            Entry.shop_id == current_user.id,
        )
    ).scalar_one()
    return Decimal(str(raw_total)).quantize(Decimal("0.01"))


def _build_ledger_rows(
    customer_id: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], Decimal, Decimal, Decimal]:
    """Load chronological entries for current_user's customer and compute balances."""
    entries = (
        Entry.query.filter_by(shop_id=current_user.id, customer_id=customer_id)
        .order_by(Entry.entry_date.asc(), Entry.id.asc())
        .all()
    )

    running = Decimal("0.00")
    total_credits = Decimal("0.00")
    total_payments = Decimal("0.00")
    rows: list[dict[str, Any]] = []
    ledger_items: list[dict[str, Any]] = []

    for entry in entries:
        amount = Decimal(entry.amount).quantize(Decimal("0.01"))
        if entry.entry_type == "credit":
            running += amount
            total_credits += amount
        else:
            running -= amount
            total_payments += amount

        rows.append({"entry": entry, "running_balance": running})
        ledger_items.append(
            {
                "id": entry.id,
                "type": entry.entry_type,
                "amount": amount,
                "date": entry.entry_date,
            }
        )

    return rows, ledger_items, running, total_credits, total_payments


def monthly_summary(shop_id: int, months: int = 6) -> dict[str, dict[str, float]]:
    """Aggregate monthly credit and payment totals for a shop in chronological order."""
    since = today_ist() - timedelta(days=31 * months)
    entries = (
        Entry.query.filter(Entry.shop_id == shop_id, Entry.entry_date >= since)
        .order_by(Entry.entry_date.asc(), Entry.id.asc())
        .all()
    )

    buckets: dict[str, dict[str, float]] = {}
    for entry in entries:
        month_key = entry.entry_date.strftime("%Y-%m")
        if month_key not in buckets:
            buckets[month_key] = {"credit": 0.0, "payment": 0.0}
        buckets[month_key][entry.entry_type] = round(
            buckets[month_key][entry.entry_type] + float(entry.amount),
            2,
        )

    return dict(sorted(buckets.items()))


@bp.route("/")
@login_required
def dashboard() -> str:
    """Render the shop dashboard with KPI totals, top debtors, and monthly chart data."""
    raw_total = db.session.execute(
        db.select(func.coalesce(func.sum(SIGNED), 0)).where(Entry.shop_id == current_user.id)
    ).scalar_one()
    total = Decimal(str(raw_total)).quantize(Decimal("0.01"))

    active_customers = Customer.query.filter_by(
        shop_id=current_user.id,
        is_active=True,
    ).all()

    # Load all active customers' entries in one shop-scoped query to avoid N+1 queries.
    shop_entries = (
        Entry.query.join(Customer, Entry.customer_id == Customer.id)
        .filter(
            Entry.shop_id == current_user.id,
            Customer.shop_id == current_user.id,
            Customer.is_active.is_(True),
        )
        .order_by(Entry.entry_date.asc(), Entry.id.asc())
        .all()
    )

    entries_by_customer: dict[int, list[Entry]] = defaultdict(list)
    for entry in shop_entries:
        entries_by_customer[entry.customer_id].append(entry)

    today = today_ist()
    customers_with_dues = 0
    overdue_count = 0
    debtors: list[dict[str, Any]] = []

    for customer in active_customers:
        cust_balance = Decimal("0.00")
        ledger_items: list[dict[str, Any]] = []
        for entry in entries_by_customer.get(customer.id, []):
            amount = Decimal(entry.amount).quantize(Decimal("0.01"))
            cust_balance += amount if entry.entry_type == "credit" else -amount
            ledger_items.append(
                {
                    "id": entry.id,
                    "type": entry.entry_type,
                    "amount": amount,
                    "date": entry.entry_date,
                }
            )

        if cust_balance > Decimal("0.00"):
            customers_with_dues += 1
            debtors.append({"customer": customer, "balance": cust_balance})

        results, _ = allocate_fifo(ledger_items)
        if is_customer_overdue(results, today, current_user.late_days):
            overdue_count += 1

    debtors.sort(key=lambda item: (-item["balance"], item["customer"].name.lower()))
    top = debtors[:5]

    return render_template(
        "dashboard.html",
        total=total,
        customers_with_dues=customers_with_dues,
        overdue_count=overdue_count,
        top=top,
        summary=monthly_summary(current_user.id),
    )


@bp.get("/export/entries.csv")
@login_required
def export_entries() -> Response:
    """Export all ledger entries for the current shop as a formula-safe CSV download."""
    rows = (
        db.session.query(Entry, Customer.name)
        .join(Customer, Entry.customer_id == Customer.id)
        .filter(Entry.shop_id == current_user.id)
        .order_by(Entry.entry_date.asc(), Entry.id.asc())
        .all()
    )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["date", "customer", "type", "amount", "mode", "note"])
    for entry, customer_name in rows:
        writer.writerow(
            [
                _safe_csv(entry.entry_date.isoformat()),
                _safe_csv(customer_name),
                _safe_csv(entry.entry_type),
                _safe_csv(f"{Decimal(entry.amount):.2f}"),
                _safe_csv(entry.mode or ""),
                _safe_csv(entry.note or ""),
            ]
        )

    log_audit(
        current_user.id,
        "export_csv",
        target=f"shop:{current_user.id}",
        ip_address=request.remote_addr,
    )

    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=smartkhata_entries.csv"},
    )


@bp.post("/ui-language")
@login_required
def set_ui_language() -> Response:
    """Store the authenticated shop's UI language preference ('en' or 'ta') in session."""
    lang = (request.form.get("lang") or "en").strip().lower()
    session["ui_lang"] = lang if lang in ("en", "ta") else "en"
    return redirect(url_for("main.dashboard"))


def _customer_summaries(customer_list: list[Customer]) -> dict[int, dict[str, Any]]:
    """Compute read-only balance, overdue/advance status, and risk badge for /customers rows."""
    if not customer_list:
        return {}

    customer_ids = [cust.id for cust in customer_list]
    entries = (
        Entry.query.filter(
            Entry.shop_id == current_user.id,
            Entry.customer_id.in_(customer_ids),
        )
        .order_by(Entry.entry_date.asc(), Entry.id.asc())
        .all()
    )
    entries_by_cust: dict[int, list[Entry]] = defaultdict(list)
    for entry in entries:
        entries_by_cust[entry.customer_id].append(entry)

    today = today_ist()
    summaries: dict[int, dict[str, Any]] = {}
    for cust in customer_list:
        balance = Decimal("0.00")
        ledger_items: list[dict[str, Any]] = []
        for entry in entries_by_cust.get(cust.id, []):
            amount = Decimal(entry.amount).quantize(Decimal("0.01"))
            balance += amount if entry.entry_type == "credit" else -amount
            ledger_items.append(
                {
                    "id": entry.id,
                    "type": entry.entry_type,
                    "amount": amount,
                    "date": entry.entry_date,
                }
            )
        results, advance = allocate_fifo(ledger_items)
        overdue = is_customer_overdue(results, today, current_user.late_days)
        risk = score_customer(ledger_items, today, current_user.late_days)
        summaries[cust.id] = {
            "balance": balance,
            "advance": advance,
            "overdue": overdue,
            "risk": risk,
        }
    return summaries


@bp.route("/customers", methods=["GET", "POST"])
@login_required
def customers() -> str | Response:
    """List/search active shop customers or create a new customer."""
    if request.method == "POST":
        parsed = _parse_customer_form()
        if parsed is None:
            active = _active_customers()
            return render_template(
                "customers.html",
                customers=active,
                summaries=_customer_summaries(active),
                q="",
            )

        name, phone, notes, consent = parsed
        customer = Customer(
            shop_id=current_user.id,
            name=name,
            phone=phone,
            notes=notes,
            consent_messaging=consent,
        )
        db.session.add(customer)
        db.session.commit()
        flash("Customer added.")
        return redirect(url_for("main.customer_detail", customer_id=customer.id))

    q = (request.args.get("q") or "").strip()
    active = _active_customers(q)
    return render_template(
        "customers.html",
        customers=active,
        summaries=_customer_summaries(active),
        q=q,
    )


@bp.get("/customers/<int:customer_id>")
@login_required
def customer_detail(customer_id: int) -> str:
    """Render paginated customer ledger details, FIFO overdue status, and net balance."""
    customer = own_customer_or_404(customer_id)
    rows, ledger_items, balance, _, _ = _build_ledger_rows(customer.id)

    rows.reverse()
    per_page = 50
    total_pages = max(1, (len(rows) + per_page - 1) // per_page)
    try:
        page = int(request.args.get("page", 1))
    except ValueError:
        page = 1
    page = max(1, min(page, total_pages))
    start = (page - 1) * per_page
    paged_rows = rows[start : start + per_page]

    results, advance = allocate_fifo(ledger_items)
    overdue = is_customer_overdue(results, today_ist(), current_user.late_days)
    risk = score_customer(ledger_items, today_ist(), current_user.late_days)
    last_reminder = (
        Reminder.query.filter_by(customer_id=customer.id, shop_id=current_user.id)
        .order_by(Reminder.sent_at.desc(), Reminder.id.desc())
        .first()
    )

    return render_template(
        "customer_detail.html",
        customer=customer,
        rows=paged_rows,
        balance=balance,
        advance=advance,
        overdue=overdue,
        risk=risk,
        last_reminder=last_reminder,
        today=today_ist().isoformat(),
        page=page,
        total_pages=total_pages,
    )


@bp.get("/customers/<int:customer_id>/statement")
@login_required
def customer_statement(customer_id: int) -> str:
    """Render a printable ledger statement for an owned active customer."""
    customer = own_customer_or_404(customer_id)
    rows, _, balance, total_credits, total_payments = _build_ledger_rows(customer.id)

    return render_template(
        "statement.html",
        customer=customer,
        rows=rows,
        balance=balance,
        total_credits=total_credits,
        total_payments=total_payments,
        generated_on=today_ist().isoformat(),
    )


@bp.post("/customers/<int:customer_id>/entries")
@login_required
def add_entry(customer_id: int) -> Response:
    """Validate and record a credit or payment ledger entry for an owned customer."""
    customer = own_customer_or_404(customer_id)
    detail_url = url_for("main.customer_detail", customer_id=customer.id)

    entry_type = (request.form.get("entry_type") or "").strip()
    if entry_type not in ("credit", "payment"):
        flash("Entry type must be credit or payment.")
        return redirect(detail_url)

    try:
        amount = parse_amount(request.form.get("amount"))
        when = parse_date(request.form.get("entry_date") or today_ist().isoformat())
    except ValueError as exc:
        flash(str(exc))
        return redirect(detail_url)

    raw_mode = (request.form.get("mode") or "").strip()
    mode = raw_mode if raw_mode in ("cash", "upi", "other") else None
    note = (request.form.get("note") or "").strip()[:200] or None

    entry = Entry(
        shop_id=current_user.id,
        customer_id=customer.id,
        entry_type=entry_type,
        amount=amount,
        entry_date=when,
        mode=mode,
        note=note,
    )
    db.session.add(entry)
    db.session.commit()

    _, ledger_items, _, _, _ = _build_ledger_rows(customer.id)
    risk = score_customer(ledger_items, today_ist(), current_user.late_days)
    if risk["probability"] is not None:
        db.session.add(
            RiskScore(
                customer_id=customer.id,
                probability_late=risk["probability"],
                level=risk["level"],
                reasons="; ".join(risk["reasons"]),
                model_name=risk["model"],
            )
        )
        db.session.commit()

    flash("Entry saved.")
    return redirect(detail_url)


@bp.post("/customers/<int:customer_id>/remind")
@login_required
@limiter.limit("30 per hour", methods=["POST"])
def remind(customer_id: int) -> Response:
    """Validate reminder eligibility, log the reminder metadata, and redirect to WhatsApp."""
    customer = own_customer_or_404(customer_id)
    detail_url = url_for("main.customer_detail", customer_id=customer.id)

    if not (customer.consent_messaging and customer.phone):
        flash("Customer needs both messaging consent and a valid phone number.")
        return redirect(detail_url)

    balance = balance_of(customer.id)
    if balance <= Decimal("0.00"):
        flash("Customer has no pending balance to remind.")
        return redirect(detail_url)

    last_reminder = (
        Reminder.query.filter_by(customer_id=customer.id, shop_id=current_user.id)
        .order_by(Reminder.sent_at.desc(), Reminder.id.desc())
        .first()
    )
    if last_reminder is not None:
        sent_at = last_reminder.sent_at
        if sent_at.tzinfo is None:
            sent_at = sent_at.replace(tzinfo=UTC)
        if datetime.now(UTC) - sent_at < timedelta(days=3):
            flash("A reminder was already sent in the last 3 days. Please wait.")
            return redirect(detail_url)

    raw_lang = (request.form.get("language") or "").strip().lower()
    language = raw_lang if raw_lang in ("en", "ta") else current_user.language
    raw_tone = (request.form.get("tone") or "").strip().lower()
    tone = raw_tone if raw_tone in ("polite", "firm") else current_user.tone

    template, used_ai = reminders.get_template(language, tone)
    first_name = customer.name.split()[0]
    message = reminders.fill_template(template, first_name, balance, current_user.name)

    reminder = Reminder(
        shop_id=current_user.id,
        customer_id=customer.id,
        language=language,
        tone=tone,
        amount_at_send=balance,
        used_ai=used_ai,
    )
    db.session.add(reminder)
    db.session.commit()
    return redirect(reminders.build_wa_link(customer.phone, message))


@bp.route("/customers/<int:customer_id>/edit", methods=["GET", "POST"])
@login_required
def edit_customer(customer_id: int) -> str | Response:
    """Display or process edits to an owned active customer."""
    customer = own_customer_or_404(customer_id)

    if request.method == "POST":
        parsed = _parse_customer_form()
        if parsed is None:
            return render_template("customer_edit.html", customer=customer)

        name, phone, notes, consent = parsed
        customer.name = name
        customer.phone = phone
        customer.notes = notes
        customer.consent_messaging = consent
        db.session.commit()
        flash("Customer updated.")
        return redirect(url_for("main.customer_detail", customer_id=customer.id))

    return render_template("customer_edit.html", customer=customer)


@bp.post("/customers/<int:customer_id>/delete")
@login_required
def delete_customer(customer_id: int) -> Response:
    """Soft-delete an owned customer so historical ledger records remain intact."""
    customer = own_customer_or_404(customer_id)
    customer.is_active = False
    db.session.commit()
    log_audit(
        current_user.id,
        "customer_delete",
        target=f"customer:{customer.id}",
        ip_address=request.remote_addr,
    )
    flash("Customer removed.")
    return redirect(url_for("main.customers"))


@bp.get("/health")
def health() -> dict[str, str]:
    """Verify database connectivity and return application health status."""
    db.session.execute(db.text("select 1"))
    return {"status": "ok"}
