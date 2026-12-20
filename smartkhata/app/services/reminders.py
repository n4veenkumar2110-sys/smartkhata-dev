"""Plain-Python reminder templates, Gemini AI integration, caching, and WhatsApp links."""

import logging
import os
import urllib.parse
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal

from app.utils import today_ist

logger = logging.getLogger(__name__)

PLACEHOLDERS = ("{NAME}", "{AMOUNT}", "{SHOP}")

FALLBACK: dict[tuple[str, str], str] = {
    ("en", "polite"): (
        "Hello {NAME}, this is a gentle reminder from {SHOP} that Rs. {AMOUNT} is pending on "
        "your account. Kindly settle it when convenient. Thank you!"
    ),
    ("en", "firm"): (
        "Dear {NAME}, your balance of Rs. {AMOUNT} at {SHOP} is overdue. Please clear the "
        "pending amount at the earliest. Thank you."
    ),
    ("ta", "polite"): (
        "வணக்கம் {NAME}, {SHOP} கடையில் உங்கள் கணக்கில் ரூ. {AMOUNT} நிலுவையில் உள்ளது. "
        "வசதியான நேரத்தில் செலுத்துமாறு அன்புடன் கேட்டுக்கொள்கிறோம். நன்றி!"
    ),
    ("ta", "firm"): (
        "வணக்கம் {NAME}, {SHOP} கடையில் நிலுவையில் உள்ள ரூ. {AMOUNT} தொகையை "
        "விரைவில் செலுத்துமாறு கேட்டுக்கொள்கிறோம். நன்றி."
    ),
}

STATS: dict[str, int] = {"ai_hits": 0, "cache_hits": 0, "fallbacks": 0}
_cache: dict[tuple[str, str, str], tuple[str, bool]] = {}


def is_valid_template(text: str | None) -> bool:
    """Return True if text is <= 400 chars, has no URLs, and includes all placeholders."""
    if not text or not text.strip() or len(text) > 400:
        return False
    lowered = text.lower()
    if "http" in lowered or "www." in lowered:
        return False
    return all(placeholder in text for placeholder in PLACEHOLDERS)


def ask_gemini(language: str, tone: str) -> str | None:
    """Request a placeholder-only reminder template from Gemini without sending PII."""
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        return None

    lang_label = "Tamil (use Tamil script)" if language == "ta" else "simple English"
    tone_label = "firm" if tone == "firm" else "polite"
    prompt = (
        f"Write a short payment reminder message in {lang_label} with a {tone_label} tone. "
        "Include the exact literal placeholders {NAME}, {AMOUNT}, and {SHOP}. "
        "Use at most 3 sentences. Do not include any links, URLs, phone numbers, or real facts."
    )
    model = (os.environ.get("GEMINI_MODEL") or "gemini-2.5-flash").strip() or "gemini-2.5-flash"

    try:
        from google import genai

        client = genai.Client(api_key=key)
        response = client.models.generate_content(model=model, contents=prompt)
        return (response.text or "").strip() or None
    except Exception as exc:  # noqa: BLE001 - fall back cleanly on any Gemini SDK/network error
        logger.warning(
            "gemini_call_failed lang=%s tone=%s error=%s",
            language,
            tone,
            type(exc).__name__,
        )
        return None


def get_template(
    language: str,
    tone: str,
    ask: Callable[[str, str], str | None] | None = None,
    timeout: float = 8.0,
    today: date | None = None,
) -> tuple[str, bool]:
    """Return a cached or generated (template, used_ai) pair with safe static fallback."""
    lang = (language or "").strip().lower()
    lang = lang if lang in ("ta", "en") else "en"
    norm_tone = (tone or "").strip().lower()
    norm_tone = norm_tone if norm_tone in ("polite", "firm") else "polite"

    day = (today or today_ist()).isoformat()
    cache_key = (lang, norm_tone, day)
    if cache_key in _cache:
        STATS["cache_hits"] += 1
        return _cache[cache_key]

    fallback = FALLBACK[(lang, norm_tone)]
    ask_fn = ask if ask is not None else ask_gemini

    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(ask_fn, lang, norm_tone)
    try:
        candidate = future.result(timeout=timeout)
    except Exception:  # noqa: BLE001 - fall back to static template on any AI/timeout error
        pool.shutdown(wait=False, cancel_futures=True)
        STATS["fallbacks"] += 1
        logger.info("reminder_template source=fallback lang=%s tone=%s", lang, norm_tone)
        result = (fallback, False)
        _cache[cache_key] = result
        return result
    pool.shutdown(wait=False)

    if candidate is not None and is_valid_template(candidate):
        STATS["ai_hits"] += 1
        logger.info("reminder_template source=gemini lang=%s tone=%s", lang, norm_tone)
        result = (candidate, True)
    else:
        STATS["fallbacks"] += 1
        logger.info("reminder_template source=fallback lang=%s tone=%s", lang, norm_tone)
        result = (fallback, False)

    _cache[cache_key] = result
    return result


def fill_template(template: str, name: str, amount: Decimal, shop: str) -> str:
    """Substitute customer first name, formatted amount, and shop name into template."""
    formatted_amount = f"{amount:,.0f}"
    return (
        template.replace("{NAME}", name)
        .replace("{AMOUNT}", formatted_amount)
        .replace("{SHOP}", shop)
    )


def build_wa_link(phone91: str, message: str) -> str:
    """Build a URL-encoded WhatsApp wa.me deep link for an Indian 91-prefixed phone."""
    encoded = urllib.parse.quote(message, safe="")
    return f"https://wa.me/{phone91}?text={encoded}"
