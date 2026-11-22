"""Colour token values read straight from static/css/tokens.css (for the styleguide and tests).

Colour tokens read from static/css/tokens.css, the one source: the styleguide table and the tests use these values
instead of a copy that could drift. scripts/contrast.py reads the same file without Django.
"""
import re
from functools import lru_cache
from pathlib import Path

from django.conf import settings

HEX_TOKEN = re.compile(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})\s*;")


def tokens_css():
    """The text of tokens.css."""
    return (Path(settings.BASE_DIR) / "static" / "css" / "tokens.css").read_text(encoding="utf-8")


def rule(css, selector_start):
    """The declarations of the first rule whose selector starts with `selector_start`."""
    start = css.index(selector_start)
    return css[css.index("{", start) + 1:css.index("}", start)]


def hex_tokens(declarations):
    """A "token name → #RRGGBB" dictionary (upper case)."""
    return {name: value.upper() for name, value in HEX_TOKEN.findall(declarations)}


@lru_cache(maxsize=1)
def _parsed(css):
    """Light and dark values from the tokens.css text (cached by file content)."""
    light = hex_tokens(rule(css, ':root,\n[data-theme="light"]'))
    dark = hex_tokens(rule(css, '[data-theme="dark"],\n.band'))
    band = re.search(r'\[data-theme="dark"\] \{ --band-bg: (#[0-9A-Fa-f]{6}); \}', css)
    if band:
        light["band-bg"] = dark["band-bg"] = band.group(1).upper()
    return {"light": light, "dark": dark}


def theme_tokens():
    """{"light": {...}, "dark": {...}}: colours of both themes from tokens.css."""
    return _parsed(tokens_css())
