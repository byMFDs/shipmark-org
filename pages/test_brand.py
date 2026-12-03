"""Checks of the S logo, raster exports and the account badges."""
import re
import hashlib
import io
import xml.etree.ElementTree as ET

from PIL import Image

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from config import branding
from pages.brand_icons import apple_touch_icon, favicon_ico, favicon_png, mark_path, path_mask

S_PATH_SHA256 = "d93e2fad7ff6be78ccb8e77330ee7b18f2535c80937979448d4094f28d518bb5"


# Read a static file.
def read(path, mode="r"):
    with open(finders.find(path), mode, **({} if "b" in mode else {"encoding": "utf-8"})) as fh:
        return fh.read()


class BrandFilesTests(SimpleTestCase):
    """Brand files are in place and consistent."""
    # Test: every svg uses the same S mark.
    def test_every_svg_uses_the_traced_s(self):
        self.assertEqual(hashlib.sha256(mark_path().encode()).hexdigest(), S_PATH_SHA256)
        for path in (branding.LOGO, branding.LOGO_MARK, branding.LOGO_DARK, branding.LOGO_MARK_DARK):
            with self.subTest(path=path):
                self.assertIn(f'd="{mark_path()}"', read(path))

    def test_raster_icons_are_drawn_from_the_current_mark(self):
        """Fails when logo-mark.svg changed but `python manage.py make_icons` was not run."""
        self.assertEqual(read(branding.FAVICON_ICO, "rb"), favicon_ico())
        self.assertEqual(read(branding.APPLE_TOUCH_ICON, "rb"), apple_touch_icon())
        self.assertEqual(read("brand/favicon.png", "rb"), favicon_png())

    # Test: raster sizes and corner colour.
    def test_raster_sizes_and_corner_colour(self):
        for name, expected in (("brand/favicon.png", (32, 32)), (branding.APPLE_TOUCH_ICON, (180, 180)),
                               (branding.APP_ICON, (512, 512)), (branding.OG_DEFAULT_IMAGE, (1200, 630))):
            with self.subTest(name=name):
                image = Image.open(io.BytesIO(read(name, "rb")))
                self.assertEqual(image.size, expected)
                corner = image.convert("RGBA").getpixel((0, 0))
                if name == branding.OG_DEFAULT_IMAGE:
                    self.assertEqual(corner, (22, 21, 15, 255))  # ink
                elif name == branding.APPLE_TOUCH_ICON:
                    self.assertEqual(corner, (43, 61, 174, 255))  # a full square: iOS rounds the corners itself
                else:
                    self.assertLess(corner[3], 255)  # rounded tile: the corner pixel is transparent

    # Test: the vector app icon carries the same mark in the same colours as the raster icons.
    def test_vector_app_icon_uses_the_same_mark(self):
        svg = read("brand/app-icon.svg")
        self.assertIn(f'd="{mark_path()}"', svg)
        self.assertIn('fill="#2B3DAE"', svg)
        self.assertIn('fill="#F2F0EB"', svg)

    # Test: overlapping outlined letters use nonzero fill.
    def test_overlapping_outlined_letters_use_nonzero_fill(self):
        # Two overlapping contours with the same winding stay filled (e.g. the h stem and shoulder).
        mask = path_mask("M0 0H8V8H0ZM4 0H12V8H4Z", (12, 8), 1)
        self.assertEqual(mask.getpixel((6, 4)), 255)
        self.assertEqual(mask.getpixel((2, 4)), 255)

    # Test: both account badges are cut-out shapes in currentColor, so CSS colours them in both themes.
    def test_account_badges_are_drawn_in_current_colour(self):
        moderator = ET.fromstring(read("icons/badge-moderator.svg"))
        official = ET.fromstring(read("icons/badge-official.svg"))
        (shield,) = list(moderator)
        self.assertEqual(shield.tag.rsplit("}", 1)[-1], "path")
        self.assertEqual(shield.get("fill"), "currentColor")
        self.assertEqual(shield.get("fill-rule"), "evenodd")
        self.assertEqual(next(iter(official)).get("href"), "#account-rosette")


class IconLinksTests(TestCase):
    """Icon links in the head."""
    # Test: pages link icons with a content version.
    def test_pages_link_icons_with_a_content_version(self):
        html = self.client.get("/").content.decode()
        for path in (branding.FAVICON_ICO, branding.APPLE_TOUCH_ICON, "brand/favicon.png"):
            with self.subTest(path=path):
                self.assertRegex(html, re.escape(f"/static/{path}?v=") + r"[0-9a-f]{10}\"")
        self.assertNotIn("corner", html)
        self.assertNotIn("favicon.svg", html)

    # Test: admin tab icon is the png.
    def test_admin_tab_icon_is_the_png(self):
        response = self.client.get(reverse("admin:login"))
        self.assertContains(response, "brand/favicon.png")
        self.assertNotContains(response, "favicon.svg")

    # Test: favicon ico redirects to the static file.
    def test_favicon_ico_redirects_to_the_static_file(self):
        response = self.client.get("/favicon.ico")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], f"/static/{branding.FAVICON_ICO}")

    # Test: SITE_URL defaults to localhost in development.
    def test_site_url_defaults(self):
        self.assertEqual(settings.SITE_URL, "http://localhost:8000")
        from config.tests import ProductionSettingsTests

        result = ProductionSettingsTests._manage(self, "shell", "-c", "from django.conf import settings as s; print(s.SITE_URL)")
        self.assertIn("https://shipmark.org", result.stdout, result.stderr)
        result = ProductionSettingsTests._manage(self, "check", SITE_URL="http://shipmark.org")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SITE_URL must start with https://", result.stderr)


class BrandMarkupTests(TestCase):
    """The new marks appear in the header, footer and badge without changing the popover."""
    # Test: header and footer inline the current s mark.
    def test_header_and_footer_inline_the_current_s_mark(self):
        html = self.client.get("/").content.decode()
        for tag in ("header", "footer"):
            with self.subTest(tag=tag):
                part = re.search(rf"<{tag}\b.*?</{tag}>", html, re.S).group()
                self.assertIn(f'd="{mark_path()}"', part)
                self.assertIn('class="logo-word"', part)

    # Test: moderator button uses the svg and keeps popover hooks.
    def test_moderator_button_uses_the_new_svg_and_keeps_popover_hooks(self):
        from accounts import badges
        from projects.tests import make_user
        user = make_user("mark-review")
        badges.grant(user, "moderator")
        html = self.client.get("/u/mark-review/").content.decode()
        button = re.search(r'<button[^>]*data-badge="moderator".*?</button>', html, re.S).group()
        self.assertIn('fill="currentColor"', button)
        self.assertNotIn('<use', button)
        self.assertIn('aria-haspopup="dialog"', button)
        self.assertIn('id="badge-tpl-moderator"', html)
        self.assertIn("Moderators can review reports.", html)
