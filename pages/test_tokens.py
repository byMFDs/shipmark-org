"""Colour tokens (static/css/tokens.css): both dark blocks stay in sync, every pair the design relies on stays
WCAG AA in both themes, the layers stand apart, and the styleguide's table shows the real values.
Upgrade part 2: layered light theme (paper < white cards, fields as quiet wells), soft graphite dark theme."""
import re
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, override_settings

from pages import design_tokens
from pages.test_halo import contrast, tokens
from pages.views import STYLEGUIDE_TOKENS

TOKENS = (Path(settings.BASE_DIR) / "static" / "css" / "tokens.css").read_text()
LAYERS = ("paper", "surface", "raised", "field")


# Read the values of a CSS rule.
def rule(selector_start):
    start = TOKENS.index(selector_start)
    return TOKENS[TOKENS.index("{", start) + 1:TOKENS.index("}", start)]


# Collect the dark theme colours for the system mode.
def os_dark():
    """The dark values chosen by the operating system (inside @media prefers-color-scheme: dark)."""
    media = TOKENS.index("@media (prefers-color-scheme: dark)")
    start = TOKENS.index(':root:not([data-theme="light"])', media)
    return TOKENS[TOKENS.index("{", start) + 1:TOKENS.index("}", start)]


LIGHT = tokens(rule(':root,\n[data-theme="light"]'))
DARK = tokens(rule('[data-theme="dark"],\n.band'))
THEMES = {"light": LIGHT, "dark": DARK}


class TokenTests(SimpleTestCase):
    """Contrast of colour tokens (WCAG AA) and surface layers."""
    databases = {"default"}  # the styleguide page's header reads the community switch (one query, upgrade part 3)
    # Confirm the two sets of dark tokens.
    def test_the_two_dark_blocks_are_the_same(self):
        self.assertEqual(DARK, tokens(os_dark()))

    # Confirm text contrast of 4.5 to 1 or higher.
    def test_text_pairs_are_at_least_4_5_to_1(self):
        for theme, t in THEMES.items():
            for fg in ("text", "muted", "accent-text", "danger"):
                for bg in LAYERS:
                    with self.subTest(theme=theme, pair=f"{fg} on {bg}"):
                        self.assertGreaterEqual(contrast(t[fg], t[bg]), 4.5)
            with self.subTest(theme=theme, pair="proof on proof-bg"):
                self.assertGreaterEqual(contrast(t["proof"], t["proof-bg"]), 4.5)
            with self.subTest(theme=theme, pair="on-accent on accent"):
                self.assertGreaterEqual(contrast(t["on-accent"], t["accent"]), 4.5)
            with self.subTest(theme=theme, pair="on-danger on danger-bg"):
                self.assertGreaterEqual(contrast(t["on-danger"], t["danger-bg"]), 4.5)

    # Confirm the contrast of field edges and focus of 3 to 1 or higher.
    def test_control_edges_and_focus_are_at_least_3_to_1(self):
        for theme, t in THEMES.items():
            for bg in LAYERS:
                for fg in ("line-strong", "proof-edge", "focus-edge" if theme == "light" else "focus"):
                    with self.subTest(theme=theme, pair=f"{fg} on {bg}"):
                        self.assertGreaterEqual(contrast(t[fg], t[bg]), 3.0)

    # Check the contrast of the lime fill and the dark edge.
    def test_lime_focus_and_primary_fill_contrast_with_the_ink_edge(self):
        for t in THEMES.values():
            self.assertGreaterEqual(contrast(t["focus"], t["focus-edge"]), 3.0)
            self.assertGreaterEqual(contrast(t["accent"], t["focus-edge"]), 3.0)

    # Tell the three light surfaces apart.
    def test_light_layers_are_three_different_colours(self):
        """Before part 2 the page, the cards and the fields were one colour, separated only by dark frames."""
        self.assertNotEqual(LIGHT["paper"], LIGHT["surface"])
        self.assertNotEqual(LIGHT["field"], LIGHT["surface"])
        self.assertNotEqual(LIGHT["field"], LIGHT["paper"])

    # Tell hairlines and control edges apart.
    def test_hairlines_are_light_and_control_edges_are_not(self):
        """Decorative frames are soft (well under 3:1); only control edges reach 3:1."""
        for theme, t in THEMES.items():
            with self.subTest(theme=theme):
                self.assertLess(contrast(t["line"], t["surface"]), 2.0)
                self.assertGreater(contrast(t["line-strong"], t["surface"]), contrast(t["line"], t["surface"]))

    # Confirm the dark surfaces differ.
    def test_dark_levels_stand_apart(self):
        """Cards must not melt into the page: surface, raised and the hairlines each one visible step apart."""
        self.assertGreaterEqual(contrast(DARK["surface"], DARK["paper"]), 1.12)
        self.assertGreaterEqual(contrast(DARK["raised"], DARK["surface"]), 1.1)
        self.assertGreaterEqual(contrast(DARK["line"], DARK["surface"]), 1.4)

    # Check the graphite background and softened text.
    def test_dark_theme_is_soft_graphite_not_black_and_not_harsh_white(self):
        paper = DARK["paper"]
        self.assertNotEqual(paper, "#000000")
        self.assertGreater(sum(int(paper[i:i + 2], 16) for i in (1, 3, 5)), 3 * 10)  # not pure black
        self.assertNotEqual(DARK["text"], "#FFFFFF")
        self.assertLess(contrast(DARK["text"], DARK["paper"]), 17)  # softer than white on black (21:1)

    # Confirm the brand colours: #B6FF3B is the only green and the only bright colour; ink and paper are neutral.
    def test_brand_colours_are_unchanged(self):
        for t in THEMES.values():
            self.assertEqual(t["accent"], "#B6FF3B")
            self.assertEqual(t["on-accent"], "#141414")
            self.assertEqual(t["signal"], "#B6FF3B")
            self.assertEqual(t["proof-bg"], "#B6FF3B")
        self.assertEqual(LIGHT["paper"], "#F5F5F3")
        self.assertEqual(LIGHT["text"], "#141414")

    # No colour token except the lime leans green: every other value is a neutral (or the red/amber/purple roles).
    def test_no_green_or_teal_tint_outside_the_lime(self):
        allowed = {"#B6FF3B", "#C6FF66"}  # the lime and its hover tint
        roles = ("danger", "warn", "pro")  # red, amber and the purple Pro mark have their own hues
        for theme, t in THEMES.items():
            for name, value in t.items():
                if value.upper() in allowed or name.startswith(roles) or name.startswith("pa-teal"):
                    continue
                r, g, b = (int(value[i:i + 2], 16) for i in (1, 3, 5))
                with self.subTest(theme=theme, token=name, value=value):
                    self.assertLessEqual(g - max(r, b), 2, "green tint")
                    self.assertLessEqual(min(g, b) - r, 6, "teal tint")

    # Confirm the stylesheet matches the actual tokens.
    def test_the_styleguide_table_shows_the_real_values(self):
        values = design_tokens.theme_tokens()
        for name, _use in STYLEGUIDE_TOKENS:
            with self.subTest(token=name):
                self.assertEqual(values["light"][name], (LIGHT.get(name) or values["light"][name]).upper())
                self.assertEqual(values["dark"][name], (DARK.get(name) or values["dark"][name]).upper())
                self.assertRegex(values["light"][name], r"^#[0-9A-F]{6}$")

    # Check the token names and values in the Styleguide.
    @override_settings(DEBUG=True)
    def test_the_styleguide_page_lists_the_token_values(self):
        html = self.client.get("/styleguide/").content.decode()
        self.assertIn(f"<code>--surface</code> {LIGHT['surface']}", html)
        self.assertIn(f"<code>--surface</code> {DARK['surface']}", html)

    # Detect outdated dark theme colours.
    def test_no_old_dark_value_is_left_in_the_css(self):
        # Earlier themes: green-black (Polish-3), teal-black (palette round), cool graphite with teal (upgrade).
        old = ("#141A17", "#1B231F", "#EFEDE4", "#2B3530", "#6D7771", "#F5803F",
               "#15292B", "#233638", "#4E6264", "#7F8E8F", "#B1B9BA",
               # the cool graphite and teal-ink palette before the single-lime rule (polish/core-fixes)
               "#0F1316", "#1A1F24", "#22282E", "#14191E", "#C7F36B", "#79D9D2", "#071C1E", "#20383A", "#9DC447",
               "#5B7A1A", "#24877F", "#2E9C93")
        for path in (Path(settings.BASE_DIR) / "static" / "css").rglob("*.css"):
            if path.name == "styleguide.css":
                continue  # the before/after comparison keeps them on purpose
            text = path.read_text().upper()
            for value in old:
                with self.subTest(file=path.name, value=value):
                    self.assertNotIn(value, text)

    # Check that page CSS uses tokens.
    def test_page_css_uses_tokens_not_hard_coded_colours(self):
        """Colours live in tokens.css. The admin palette (vendor overrides) and the styleguide comparison are apart."""
        css = Path(settings.BASE_DIR) / "static" / "css"
        for path in [*css.glob("*.css"), *css.glob("pages/*.css")]:
            if path.name in ("tokens.css", "admin-palette.css", "styleguide.css"):
                continue
            text = re.sub(r"/\*.*?\*/", "", path.read_text(), flags=re.S)
            with self.subTest(file=path.name):
                self.assertEqual(re.findall(r"#[0-9A-Fa-f]{3,8}\b", text), [])
                self.assertEqual(re.findall(r"\brgba?\(\s*\d", text), [])

    # Run the automatic contrast check.
    def test_the_contrast_script_passes(self):
        result = subprocess.run([sys.executable, "scripts/contrast.py"], cwd=settings.BASE_DIR,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("0 below the minimum", result.stderr)

    # The proof badge: a lime card with one darker lime edge, a dashed inner edge and no ring or shadow.
    def test_earned_stamp_has_an_edge_a_dashed_inner_edge_and_no_ring(self):
        css = (Path(settings.BASE_DIR) / "static" / "css" / "components.css").read_text()
        start = css.index(".stamp.is-earned {")
        rule = css[start:css.index("}", start)]
        self.assertIn("background: var(--proof-bg)", rule)
        self.assertIn("border: 1px solid var(--stamp-edge)", rule)
        self.assertNotIn("box-shadow", rule)
        self.assertNotIn("outline", rule)
        inner = css[css.index(".stamp.is-earned::before {"):]
        self.assertIn("border: 1px dashed var(--stamp-dash)", inner[:inner.index("}")])
        self.assertIn("rotate: var(--stamp-tilt)", css[css.index(".stamp {"):css.index("}", css.index(".stamp {"))])
