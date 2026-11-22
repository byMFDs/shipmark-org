"""Colour contrast check of static/css/tokens.css (WCAG 2.x) in both themes.

Reads the light and the dark token blocks of static/css/tokens.css and prints every colour pair the design relies on
with its WCAG contrast ratio:

- text pairs (>= 4.5:1): every text role on every layer (paper, surface, raised, field) and on the tint over each,
  text on lime, teal and danger fills, inverted text, the fixed brand colours of illustrations, the dark band;
- UI pairs (>= 3:1): control edges (--line-strong), the focus ring, the halo ring;
- depth (no minimum, for information): how far cards, menus, fields and hairlines stand off the page.

    python scripts/contrast.py              # table; exit code 1 if any pair is below its minimum
    python scripts/contrast.py --markdown   # the text rows in the docs/PALETTE.md format

No Django needed. pages/test_tokens.py checks the same rules on every test run.
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKENS = ROOT / "static" / "css" / "tokens.css"
LAYERS = ("paper", "surface", "raised", "field")
TEXT_ROLES = ("text", "muted", "accent-text", "danger", "danger-text", "warn-text")


# Return the declarations of the first rule whose selector starts with the given text.
def rule(css, selector_start):
    start = css.index(selector_start)
    return css[css.index("{", start) + 1:css.index("}", start)]


# Collect colour tokens (#RRGGBB and rgb(... / alpha)) from the rule text.
def tokens(declarations):
    found = {name: value.upper() for name, value in re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})\s*;", declarations)}
    for name, r, g, b, a in re.findall(r"--([\w-]+):\s*rgb\((\d+) (\d+) (\d+) / ([\d.]+)\)\s*;", declarations):
        found[name] = (int(r), int(g), int(b), float(a))
    return found


# Read tokens.css: light theme, dark theme, dark from the system setting, and brand constants.
def read_themes(css):
    media = css.index("@media (prefers-color-scheme: dark)")
    os_start = css.index(':root:not([data-theme="light"])', media)
    return {
        "light": tokens(rule(css, ':root,\n[data-theme="light"]')),
        "dark": tokens(rule(css, '[data-theme="dark"],\n.band')),
        "os-dark": tokens(css[css.index("{", os_start) + 1:css.index("}", os_start)]),
        "brand": tokens(rule(css, ":root {")),
        "band-bg": re.search(r'\[data-theme="dark"\] \{ --band-bg: (#[0-9A-Fa-f]{6}); \}', css).group(1).upper(),
    }


# Relative luminance of a colour by WCAG.
def luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


# Contrast of two colours (from 1 to 21).
def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


# A semi-transparent colour over a background: the result as #RRGGBB.
def over(rgba, background):
    r, g, b, alpha = rgba
    base = [int(background[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(c * alpha + bg * (1 - alpha)):02X}" for c, bg in zip((r, g, b), base))


# All pairs for one theme: (kind, foreground, colour, background, colour, minimum).
def pairs(theme, t, brand, band_bg):
    rows = []
    for fg in TEXT_ROLES:
        for bg in LAYERS:
            rows.append(("text", fg, t[fg], bg, t[bg], 4.5))
        for bg in ("paper", "surface", "raised"):
            rows.append(("text", fg, t[fg], f"tint/{bg}", over(t["tint"], t[bg]), 4.5))
    rows += [
        ("text", "proof", t["proof"], "proof-bg", t["proof-bg"], 4.5),
        ("text", "on-accent", t["on-accent"], "accent", t["accent"], 4.5),
        ("text", "on-accent", t["on-accent"], "accent-hover", t["accent-hover"], 4.5),
        ("text", "on-danger", t["on-danger"], "danger-bg", t["danger-bg"], 4.5),
        ("text", "on-danger", t["on-danger"], "danger-hover", t["danger-hover"], 4.5),
        ("text", "danger-text", t["danger-text"], "danger-tint", t["danger-tint"], 4.5),
        ("text", "warn-text", t["warn-text"], "warn-bg", t["warn-bg"], 4.5),
        ("text", "pro-text", t["pro-text"], "pro", t["pro"], 4.5),
        ("text", "paper", t["paper"], "text", t["text"], 4.5),
        # Fixed brand colours: illustrations of other products and the README badge picture (landing).
        ("text", "fixed", brand["brand-paper"], "fixed", brand["brand-rule"], 4.5),
        ("text", "fixed", brand["brand-paper"], "fixed", brand["brand-ink"], 4.5),
        ("text", "fixed", brand["brand-ink"], "fixed", brand["brand-lime"], 4.5),
        ("text", "fixed", brand["brand-ink"], "fixed", brand["brand-teal"], 4.5),
        ("text", "fixed", brand["brand-rule"], "fixed", brand["brand-paper"], 4.5),
        ("text", "fixed", brand["brand-paper"], "band-bg", band_bg, 4.5),
        # The idle shimmer: half-transparent paper sweeping over the lime / teal button under its ink label.
        ("text", "shimmer label", t["on-accent"], "shimmer/accent", over((243, 246, 247, 0.5), t["accent"]), 4.5),
        ("text", "shimmer label", t["on-accent"], "shimmer/accent-hover", over((243, 246, 247, 0.5), t["accent-hover"]), 4.5),
    ]
    for bg in LAYERS:
        for edge in ("line-strong", "danger", "warn", "pro"):
            rows.append(("ui", edge, t[edge], bg, t[bg], 3.0))
    for edge, bg in (("danger", "danger-tint"), ("warn", "warn-bg")):
        rows.append(("ui", edge, t[edge], bg, t[bg], 3.0))
    ring = "focus-edge" if theme == "light" else "focus"
    for bg in ("paper", "surface", "raised"):
        rows.append(("ui", ring, t[ring], bg, t[bg], 3.0))
        # The lit halo ring (track, comet body, comet head) stands out from the page and the card in both themes.
        for part in ("halo-lit", "halo-glow", "halo-spark"):
            rows.append(("ui", part, t[part], bg, t[bg], 3.0))
        rows.append(("ui", "proof-edge", t["proof-edge"], bg, t[bg], 3.0))
    # Profile accents (Pro): the link colour of every palette is text, so >= 4.5:1 on the page and the card.
    for palette in ("lime", "teal", "mist", "olive", "ink"):
        for bg in ("paper", "surface"):
            rows.append(("text", f"pa-{palette}-link", t[f"pa-{palette}-link"], bg, t[bg], 4.5))
    # Admin checkboxes, radios and switches when on: an ink edge in light, the lime fill itself in dark
    # (static/css/admin-palette.css). Off, they use the line-strong edge checked above.
    edge = "on-accent" if theme == "light" else "accent"
    for bg in ("surface", "field"):
        rows.append(("ui", f"admin checked edge ({edge})", t[edge], bg, t[bg], 3.0))
    rows += [
        ("ui", "focus", t["focus"], "focus-edge", t["focus-edge"], 3.0),
        ("ui", "accent", t["accent"], "focus-edge", t["focus-edge"], 3.0),
        ("ui", "halo-spark", t["halo-spark"], "halo-lit", t["halo-lit"], 3.0),
        ("depth", "surface", t["surface"], "paper", t["paper"], 0),
        ("depth", "raised", t["raised"], "surface", t["surface"], 0),
        ("depth", "field", t["field"], "surface", t["surface"], 0),
        ("depth", "line", t["line"], "paper", t["paper"], 0),
        ("depth", "line", t["line"], "surface", t["surface"], 0),
    ]
    return rows


# Print the table (or rows for PALETTE.md) and return the number of pairs below the minimum.
def main():
    parser = argparse.ArgumentParser(description="WCAG contrast of the colour tokens in static/css/tokens.css.")
    parser.add_argument("--markdown", action="store_true", help="print the text rows in the docs/PALETTE.md format")
    args = parser.parse_args()

    themes = read_themes(TOKENS.read_text(encoding="utf-8"))
    failures = []
    if themes["dark"] != themes["os-dark"]:
        failures.append("the [data-theme=dark] block and the prefers-color-scheme block differ")
    rows = [(theme, *row) for theme in ("light", "dark")
            for row in pairs(theme, themes[theme], themes["brand"], themes["band-bg"])]

    if args.markdown:
        print("| Theme | Foreground role | Hex | Background role | Hex | Contrast |")
        print("|---|---|---|---|---|---:|")
        for theme, kind, fg, fg_hex, bg, bg_hex, minimum in rows:
            if kind == "text":
                print(f"| {theme} | {fg} | {fg_hex} | {bg} | {bg_hex} | {contrast(fg_hex, bg_hex):.2f}:1 |")
    else:
        print(f"{'theme':6} {'kind':6} {'foreground':14} {'':8} {'background':22} {'':8} {'ratio':>7}  min   result")
        for theme, kind, fg, fg_hex, bg, bg_hex, minimum in rows:
            ratio = contrast(fg_hex, bg_hex)
            result = "info" if not minimum else ("ok" if ratio >= minimum else "FAIL")
            print(f"{theme:6} {kind:6} {fg:14} {fg_hex:8} {bg:22} {bg_hex:8} {ratio:6.2f}:1  {minimum or '-':<4}  {result}")
    for theme, kind, fg, fg_hex, bg, bg_hex, minimum in rows:
        if minimum and contrast(fg_hex, bg_hex) < minimum:
            failures.append(f"{theme}: {fg} {fg_hex} on {bg} {bg_hex} = {contrast(fg_hex, bg_hex):.2f}:1 < {minimum}:1")
    checked = sum(1 for row in rows if row[-1])
    print(f"\n{checked} pairs checked, {len(failures)} below the minimum.", file=sys.stderr)
    for failure in failures:
        print("FAIL " + failure, file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
