"""Minimal JSON based translation layer (English + Polish)."""

import json
import logging

from PySide6.QtCore import QLocale

from .paths import resource

SUPPORTED_LANGUAGES = ("en", "pl")

_strings: dict = {}
_fallback: dict = {}
_language = "en"

log = logging.getLogger(__name__)


def system_language() -> str:
    """Return 'pl' when Windows runs in Polish, otherwise 'en'."""
    return "pl" if QLocale.system().language() == QLocale.Language.Polish else "en"


def _load(code: str) -> dict:
    try:
        with open(resource("locales", f"{code}.json"), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        log.exception("Could not load locale %s", code)
        return {}


def set_language(code: str | None) -> str:
    """Activate a language. `auto` (or empty) follows the operating system."""
    global _strings, _fallback, _language
    if not code or code == "auto":
        _language = system_language()
    else:
        _language = code if code in SUPPORTED_LANGUAGES else "en"
    _fallback = _load("en")
    _strings = _fallback if _language == "en" else _load(_language)
    return _language


def language() -> str:
    return _language


def tr(key: str, **params) -> str:
    """Translate `key`, formatting optional named parameters."""
    text = _strings.get(key) or _fallback.get(key) or key
    if params:
        try:
            return text.format(**params)
        except (KeyError, IndexError, ValueError):
            return text
    return text
