"""The halo ring on the main buttons (POLISH3 stage 2): visible on both themes, >= 3:1 against the page.

Reads the real colours from static/css/tokens.css, so a token change that makes the ring too faint fails here.
"""
import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

CSS = Path(settings.BASE_DIR) / "static" / "css"


# Pick a CSS rule out of the styles.
def block(text, selector_start):
    """The declarations of the first rule whose selector list starts with `selector_start`."""
    start = text.index(selector_start)
    return text[text.index("{", start) + 1:text.index("}", start)]


# Read the colour tokens.
def tokens(declarations):
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})\s*;", declarations))


# Compute the relative luminance of a colour.
def luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


# Compute the contrast ratio.
def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


# Mix colours channel by channel.
def mix(a, b, t):
    return "#" + "".join(f"{round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t):02X}" for i in (1, 3, 5))


class HaloTests(SimpleTestCase):
    """The halo ring is visible in both themes (≥ 3:1)."""
    # Prepare the styles for checking the ring.
    def setUp(self):
        text = (CSS / "tokens.css").read_text()
        self.themes = {
            "light": tokens(block(text, ":root,\n[data-theme=\"light\"]")),
            "dark": tokens(block(text, "[data-theme=\"dark\"],\n.band")),
        }
        self.components = (CSS / "components.css").read_text()

    # Confirm the contrast of every ring colour on the surfaces.
    def test_every_colour_of_the_lit_ring_is_at_least_3_to_1_on_page_and_surface(self):
        """Part 7: the ring is visible in both themes (it was lost on the light page)."""
        for theme, t in self.themes.items():
            for part in ("halo-lit", "halo-glow", "halo-spark", "halo-track"):
                for background in ("paper", "surface", "raised"):
                    with self.subTest(theme=theme, part=part, background=background):
                        self.assertGreaterEqual(contrast(t[part], t[background]), 3.0)

    # Check the brightness difference between the light and the track.
    def test_the_light_stands_out_from_the_lit_track(self):
        for theme, t in self.themes.items():
            with self.subTest(theme=theme):
                self.assertGreaterEqual(contrast(t["halo-spark"], t["halo-lit"]), 3.0)

    # Confirm a continuous linear turn without a jump.
    def test_the_ring_turns_without_end_and_never_jumps_back(self):
        """The bug of part 6: one 900ms turn, then the light stopped half way round. Now: an endless linear turn that is
        paused at rest and only played on hover / focus / busy, so it stops in place when the pointer leaves."""
        layer = block(self.components, ".btn--halo::before {")
        self.assertRegex(layer, r"animation: halo-spin \d+ms linear infinite;")
        self.assertIn("animation-play-state: paused", layer)
        self.assertIn("var(--halo-lit)", layer)
        self.assertIn("var(--halo-glow)", layer)
        self.assertIn("var(--halo-spark)", layer)
        self.assertNotIn("transparent", layer)  # would show the page through the ring
        self.assertNotIn("--paper", layer)  # paper on a paper page is invisible
        lit = block(self.components, ".btn--halo:focus-visible::before,")
        self.assertIn("animation-play-state: running", lit)
        self.assertIn("opacity: 1", lit)
        hover = self.components[self.components.index(".btn--halo:hover::before {"):]
        self.assertIn("animation-play-state: running", hover[:hover.index("}")])
        frames = self.components[self.components.index("@keyframes halo-spin"):]
        self.assertIn("rotate(1turn)", frames[:frames.index("}\n}")])

    # Check the frame at rest and the static fallback.
    def test_resting_ring_matches_a_plain_control_edge_and_has_a_fallback(self):
        halo = block(self.components, ".btn--halo {")
        self.assertIn("--halo-base: var(--halo-track)", halo)
        self.assertIn("background: var(--halo-base)", halo)
        self.assertIn("--halo-base: var(--focus-edge)", block(self.components, ".btn--halo.btn--primary {"))
        self.assertIn("@supports not (background: conic-gradient", self.components)
        for theme, t in self.themes.items():
            with self.subTest(theme=theme):
                self.assertGreaterEqual(contrast(t["halo-track"], t["paper"]), 3.0)
                self.assertGreaterEqual(contrast(t["halo-track"], t["surface"]), 3.0)
