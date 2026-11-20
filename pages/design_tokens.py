"""Значення кольорових токенів, прочитані прямо з static/css/tokens.css (для styleguide і тестів).

Colour tokens read from static/css/tokens.css, the one source: the styleguide table and the tests use these values
instead of a copy that could drift. scripts/contrast.py reads the same file without Django.
"""
import re
from functools import lru_cache
from pathlib import Path

from django.conf import settings

HEX_TOKEN = re.compile(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})\s*;")


def tokens_css():
    """Текст файла tokens.css."""
    return (Path(settings.BASE_DIR) / "static" / "css" / "tokens.css").read_text(encoding="utf-8")


def rule(css, selector_start):
    """Оголошення першого правила, чий селектор починається з `selector_start`."""
    start = css.index(selector_start)
    return css[css.index("{", start) + 1:css.index("}", start)]


def hex_tokens(declarations):
    """Словник «назва токена → #RRGGBB» (великими літерами)."""
    return {name: value.upper() for name, value in HEX_TOKEN.findall(declarations)}


@lru_cache(maxsize=1)
def _parsed(css):
    """Світлі й темні значення з тексту tokens.css (кеш за вмістом файла)."""
    light = hex_tokens(rule(css, ':root,\n[data-theme="light"]'))
    dark = hex_tokens(rule(css, '[data-theme="dark"],\n.band'))
    band = re.search(r'\[data-theme="dark"\] \{ --band-bg: (#[0-9A-Fa-f]{6}); \}', css)
    if band:
        light["band-bg"] = dark["band-bg"] = band.group(1).upper()
    return {"light": light, "dark": dark}


def theme_tokens():
    """{"light": {...}, "dark": {...}}: кольори обох тем з tokens.css."""
    return _parsed(tokens_css())
