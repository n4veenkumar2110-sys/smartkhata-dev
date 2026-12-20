"""SQLAlchemy database models for SmartKhata."""

from datetime import UTC, date, datetime

from flask_login import UserMixin

from app import db


def utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class Shop(UserMixin, db.Model):
    """Shop owner account and ledger settings."""

    __tablename__ = "shops"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    owner_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(12), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    language = db.Column(db.String(2), nullable=False, default="ta")
    tone = db.Column(db.String(10), nullable=False, default="polite")
    late_days = db.Column(db.Integer, nullable=False, default=30)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class Customer(db.Model):
    """Credit customer belonging to a specific shop."""

    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    shop_id = db.Column(
        db.Integer,
        db.ForeignKey("shops.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(12))
    notes = db.Column(db.Text)
    consent_messaging = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    entries = db.relationship(
        "Entry",
        backref="customer",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )


class Entry(db.Model):
    """Credit or payment ledger entry for a customer."""

    __tablename__ = "entries"
    __table_args__ = (
        db.CheckConstraint("amount > 0", name="ck_entry_amount_positive"),
        db.CheckConstraint("entry_type in ('credit', 'payment')", name="ck_entry_type"),
        db.Index("idx_entries_customer_date", "customer_id", "entry_date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    shop_id = db.Column(
        db.Integer,
        db.ForeignKey("shops.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_id = db.Column(
        db.Integer,
        db.ForeignKey("customers.id", ondelete="CASCADE"),
        nullable=False,
    )
    entry_type = db.Column(db.String(10), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    entry_date = db.Column(db.Date, nullable=False, default=date.today)
    mode = db.Column(db.String(10))
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class Reminder(db.Model):
    """Log of payment reminders sent to a customer."""

    __tablename__ = "reminders"

    id = db.Column(db.Integer, primary_key=True)
    shop_id = db.Column(
        db.Integer,
        db.ForeignKey("shops.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id = db.Column(
        db.Integer,
        db.ForeignKey("customers.id", ondelete="CASCADE"),
        nullable=False,
    )
    channel = db.Column(db.String(10), nullable=False, default="whatsapp")
    language = db.Column(db.String(2), nullable=False)
    tone = db.Column(db.String(10), nullable=False)
    amount_at_send = db.Column(db.Numeric(12, 2), nullable=False)
    used_ai = db.Column(db.Boolean, nullable=False, default=False)
    sent_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class RiskScore(db.Model):
    """Stored payment-delay risk assessment for a customer."""

    __tablename__ = "risk_scores"

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(
        db.Integer,
        db.ForeignKey("customers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    probability_late = db.Column(db.Float)
    level = db.Column(db.String(10), nullable=False)
    reasons = db.Column(db.Text)
    model_name = db.Column(db.String(40))
    scored_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class AuditLog(db.Model):
    """Non-PII security and lifecycle audit log scoped by shop."""

    __tablename__ = "audit_log"

    id = db.Column(db.Integer, primary_key=True)
    shop_id = db.Column(
        db.Integer,
        db.ForeignKey("shops.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action = db.Column(db.String(40), nullable=False)
    target = db.Column(db.String(80))
    ip_address = db.Column(db.String(45))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


def log_audit(
    shop_id: int,
    action: str,
    target: str | None = None,
    ip_address: str | None = None,
) -> None:
    """Persist an audit log row containing only IDs and action names (zero PII)."""
    record = AuditLog(
        shop_id=shop_id,
        action=action[:40],
        target=target[:80] if target else None,
        ip_address=ip_address[:45] if ip_address else None,
    )
    db.session.add(record)
    db.session.commit()
