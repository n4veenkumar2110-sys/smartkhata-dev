"""Plain-Python i18n loader and lookup helper for English and Tamil UI labels."""

import json
from pathlib import Path

_I18N_DIR = Path(__file__).resolve().parent.parent / "i18n"


def _load_locale(code: str) -> dict[str, str]:
    """Load UTF-8 translation strings for the given locale code."""
    path = _I18N_DIR / f"{code}.json"
    if not path.is_file():
        return {}
    data: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
    return data


_TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": _load_locale("en"),
    "ta": _load_locale("ta"),
}


def translate(key: str, lang: str = "en") -> str:
    """Return the translated string for key in lang, falling back to 'en' then key."""
    norm_lang = lang if lang in _TRANSLATIONS else "en"
    if key in _TRANSLATIONS[norm_lang]:
        return _TRANSLATIONS[norm_lang][key]
    return _TRANSLATIONS["en"].get(key, key)
