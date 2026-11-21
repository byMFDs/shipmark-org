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


# Читає значення CSS-правила.
def rule(selector_start):
    start = TOKENS.index(selector_start)
    return TOKENS[TOKENS.index("{", start) + 1:TOKENS.index("}", start)]


# Збирає кольори темної теми для системного режиму.
def os_dark():
    """The dark values chosen by the operating system (inside @media prefers-color-scheme: dark)."""
    media = TOKENS.index("@media (prefers-color-scheme: dark)")
    start = TOKENS.index(':root:not([data-theme="light"])', media)
    return TOKENS[TOKENS.index("{", start) + 1:TOKENS.index("}", start)]


LIGHT = tokens(rule(':root,\n[data-theme="light"]'))
DARK = tokens(rule('[data-theme="dark"],\n.band'))
THEMES = {"light": LIGHT, "dark": DARK}


class TokenTests(SimpleTestCase):
    """Контраст кольорових токенів (WCAG AA) і шари поверхонь."""
    databases = {"default"}  # the styleguide page's header reads the community switch (one query, upgrade part 3)
    # Звіряє два набори темних токенів.
    def test_the_two_dark_blocks_are_the_same(self):
        self.assertEqual(DARK, tokens(os_dark()))

    # Звіряє текстовий контраст 4,5 до 1 або вище.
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
            with self.subTest(theme=theme, pair="on-danger on danger"):
                self.assertGreaterEqual(contrast(t["on-danger"], t["danger"]), 4.5)

    # Звіряє контраст країв полів і фокуса 3 до 1 або вище.
    def test_control_edges_and_focus_are_at_least_3_to_1(self):
        for theme, t in THEMES.items():
            for bg in LAYERS:
                for fg in ("line-strong", "proof-edge", "focus-edge" if theme == "light" else "focus"):
                    with self.subTest(theme=theme, pair=f"{fg} on {bg}"):
                        self.assertGreaterEqual(contrast(t[fg], t[bg]), 3.0)

    # Перевіряє контраст лаймової заливки й темного краю.
    def test_lime_focus_and_primary_fill_contrast_with_the_ink_edge(self):
        for t in THEMES.values():
            self.assertGreaterEqual(contrast(t["focus"], t["focus-edge"]), 3.0)
            self.assertGreaterEqual(contrast(t["accent"], t["focus-edge"]), 3.0)

    # Розрізняє три світлі поверхні.
    def test_light_layers_are_three_different_colours(self):
        """Before part 2 the page, the cards and the fields were one colour, separated only by dark frames."""
        self.assertNotEqual(LIGHT["paper"], LIGHT["surface"])
        self.assertNotEqual(LIGHT["field"], LIGHT["surface"])
        self.assertNotEqual(LIGHT["field"], LIGHT["paper"])

    # Розрізняє тонкі рамки й межі контролів.
    def test_hairlines_are_light_and_control_edges_are_not(self):
        """Decorative frames are soft (well under 3:1); only control edges reach 3:1."""
        for theme, t in THEMES.items():
            with self.subTest(theme=theme):
                self.assertLess(contrast(t["line"], t["surface"]), 2.0)
                self.assertGreater(contrast(t["line-strong"], t["surface"]), contrast(t["line"], t["surface"]))

    # Звіряє відмінність темних поверхонь.
    def test_dark_levels_stand_apart(self):
        """Cards must not melt into the page: surface, raised and the hairlines each one visible step apart."""
        self.assertGreaterEqual(contrast(DARK["surface"], DARK["paper"]), 1.12)
        self.assertGreaterEqual(contrast(DARK["raised"], DARK["surface"]), 1.1)
        self.assertGreaterEqual(contrast(DARK["line"], DARK["surface"]), 1.4)

    # Перевіряє графітове тло й пом’якшений текст.
    def test_dark_theme_is_soft_graphite_not_black_and_not_harsh_white(self):
        paper = DARK["paper"]
        self.assertNotEqual(paper, "#000000")
        self.assertGreater(sum(int(paper[i:i + 2], 16) for i in (1, 3, 5)), 3 * 10)  # not pure black
        self.assertNotEqual(DARK["text"], "#FFFFFF")
        self.assertLess(contrast(DARK["text"], DARK["paper"]), 17)  # softer than white on black (21:1)

    # Звіряє основні кольори бренду.
    def test_brand_colours_are_unchanged(self):
        for t in THEMES.values():
            self.assertEqual(t["accent"], "#C7F36B")
            self.assertEqual(t["on-accent"], "#071C1E")
            self.assertEqual(t["signal"], "#79D9D2")
        self.assertEqual(LIGHT["paper"], "#F3F6F7")
        self.assertEqual(LIGHT["text"], "#071C1E")

    # Звіряє таблицю стилів із фактичними токенами.
    def test_the_styleguide_table_shows_the_real_values(self):
        values = design_tokens.theme_tokens()
        for name, _use in STYLEGUIDE_TOKENS:
            with self.subTest(token=name):
                self.assertEqual(values["light"][name], (LIGHT.get(name) or values["light"][name]).upper())
                self.assertEqual(values["dark"][name], (DARK.get(name) or values["dark"][name]).upper())
                self.assertRegex(values["light"][name], r"^#[0-9A-F]{6}$")

    # Перевіряє назви й значення токенів у Styleguide.
    @override_settings(DEBUG=True)
    def test_the_styleguide_page_lists_the_token_values(self):
        html = self.client.get("/styleguide/").content.decode()
        self.assertIn(f"<code>--surface</code> {LIGHT['surface']}", html)
        self.assertIn(f"<code>--surface</code> {DARK['surface']}", html)

    # Виявляє застарілі кольори темної теми.
    def test_no_old_dark_value_is_left_in_the_css(self):
        # Earlier dark themes: green-black (Polish-3) and teal-black (palette round); graphite replaced both.
        old = ("#141A17", "#1B231F", "#EFEDE4", "#2B3530", "#6D7771", "#F5803F",
               "#15292B", "#233638", "#4E6264", "#7F8E8F", "#B1B9BA")
        for path in (Path(settings.BASE_DIR) / "static" / "css").rglob("*.css"):
            if path.name == "styleguide.css":
                continue  # the before/after comparison keeps them on purpose
            text = path.read_text().upper()
            for value in old:
                with self.subTest(file=path.name, value=value):
                    self.assertNotIn(value, text)

    # Перевіряє використання токенів у CSS сторінок.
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

    # Запускає автоматичну перевірку контрасту.
    def test_the_contrast_script_passes(self):
        result = subprocess.run([sys.executable, "scripts/contrast.py"], cwd=settings.BASE_DIR,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("0 below the minimum", result.stderr)

    # Штамп має один край: без внутрішнього обідка (::after), кільця чи тіні (частина 6).
    def test_earned_stamp_has_one_edge_and_no_ring(self):
        css = (Path(settings.BASE_DIR) / "static" / "css" / "components.css").read_text()
        self.assertNotIn(".stamp.is-earned::after", css)
        start = css.index(".stamp.is-earned {")
        rule = css[start:css.index("}", start)]
        self.assertIn("border: 1px solid var(--proof-edge)", rule)
        self.assertNotIn("box-shadow", rule)
        self.assertNotIn("outline", rule)
