"""Plain-Python late-payment risk scoring service using the serialized ML model."""

from datetime import date
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from app.ml.features import features_now

MODEL_PATH = Path(__file__).resolve().parent.parent / "ml" / "late_model.joblib"
MIN_CREDITS = 3

_model: dict[str, Any] | None = None


def load_model() -> dict[str, Any] | None:
    """Load and cache the serialized ML model artifact, or return None if missing."""
    global _model
    if _model is None and MODEL_PATH.is_file():
        _model = joblib.load(MODEL_PATH)
    return _model


def level_for(prob: float, low: float = 0.35, high: float = 0.65) -> str:
    """Map a predicted late-payment probability to 'low', 'medium', or 'high'."""
    if prob < low:
        return "low"
    if prob < high:
        return "medium"
    return "high"


def reasons_for(f: dict[str, float], late_days: int = 30) -> list[str]:
    """Return up to 3 plain-language risk explanations derived from customer features."""
    reasons: list[str] = []
    if f["prev_late_ratio"] >= 0.5:
        reasons.append(f"{round(f['prev_late_ratio'] * 100)}% of earlier credits were paid late")
    if f["avg_days_to_repay"] > 0.8 * late_days:
        reasons.append(f"usually takes about {round(f['avg_days_to_repay'])} days to repay")
    if f["outstanding_before"] > 0:
        reasons.append(f"Rs. {f['outstanding_before']:,.0f} is already outstanding")
    if f["amount_vs_avg"] > 1.5:
        reasons.append("this credit is larger than usual")
    return reasons[:3] or ["has paid on time so far"]


def score_customer(
    entries: list[dict[str, Any]],
    today: date,
    late_days: int = 30,
) -> dict[str, Any]:
    """Score a customer's late-payment risk or return 'unknown' if history is insufficient."""
    f = features_now(entries, today, late_days)
    model = load_model()
    if model is None or f["prev_credits"] < MIN_CREDITS:
        return {
            "probability": None,
            "level": "unknown",
            "model": None,
            "reasons": [f"Not enough history yet (needs {MIN_CREDITS} credits)"],
        }

    x = np.array([[f[name] for name in model["features"]]], dtype=float)
    prob = float(model["model"].predict_proba(x)[0][1])
    return {
        "probability": round(prob, 3),
        "level": level_for(prob),
        "model": model["name"],
        "reasons": reasons_for(f, late_days),
    }
