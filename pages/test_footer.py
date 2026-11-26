"""Site footer: one grid of link columns, a bottom bar with the copyright and the controls."""
import re
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from config import context_processors


# Return the footer link groups.
def columns(html):
    """{heading: [link labels]} from the footer."""
    footer = html[html.index('<footer class="site-footer'):]
    found = {}
    for block in re.findall(r'<nav class="site-footer__col".*?</nav>', footer, re.S):
        heading = re.search(r'<h2 class="site-footer__heading label"[^>]*>([^<]+)</h2>', block).group(1)
        found[heading] = re.findall(r'<li><a href="[^"]+">([^<]+)</a></li>', block)
    return found


class FooterTests(TestCase):
    """Footer."""
    # Open a page with the footer.
    def page(self, url="/explore/"):
        return self.client.get(url).content.decode()

    # Check the order of the three footer groups.
    def test_three_columns_in_order(self):
        found = columns(self.page())
        self.assertEqual(list(found), ["Product", "Company", "Legal"])
        self.assertEqual(found["Product"][:3], ["For You", "Discover", "News"])
        self.assertEqual(found["Company"][:2], ["About", "How proof works"])
        self.assertEqual(found["Legal"], ["Privacy", "Terms", "Cookies"])

    # Check that the Community link follows the flag.
    def test_community_link_follows_the_flag(self):
        with override_settings(COMMUNITY_ENABLED=True):
            self.assertIn("Community", columns(self.page())["Product"])
        with override_settings(COMMUNITY_ENABLED=False):
            self.assertNotIn("Community", columns(self.page())["Product"])

    # Confirm the logo, domain and short description in the footer.
    def test_brand_block_has_logo_domain_and_tagline(self):
        html = self.page()
        brand = context_processors._BRAND
        self.assertIn('class="site-footer__home"', html)
        self.assertIn(f'<p class="site-footer__domain mono">{brand.SITE_DOMAIN}</p>', html)
        self.assertIn(f'<p class="site-footer__tagline">{brand.TAGLINE}</p>', html)

    # Confirm the site name and the year in the caption.
    def test_copyright_shows_the_site_name_and_the_year_only(self):
        with mock.patch.object(context_processors._BRAND, "SITE_NAME", "Example"), \
                override_settings(LEGAL_OPERATOR_NAME="Example Person"):
            html = self.page()
        copy = re.search(r'<p class="site-footer__copy">(.*?)</p>', html).group(1)
        self.assertEqual(copy, f"&copy; {timezone.now().year} Example")
        self.assertNotIn("Example Person", html)  # who runs the site is said only in Privacy and Terms
        self.assertNotIn("production", copy.lower())
        self.assertNotIn("label", re.search(r'<p class="site-footer__copy"', html).group(0))  # not mono caps

    # Check there is no operator name in the brand.
    def test_branding_has_no_personal_name(self):
        self.assertFalse(hasattr(context_processors._BRAND, "LEGAL_OWNER_NAME"))

    # The header's language menu: a translate icon, a POST form with one button per language code, in order.
    def test_language_menu_works_without_js_and_marks_the_current_language(self):
        html = self.page()
        menu = re.search(r'<details class="lang-menu" data-menu>.*?</details>', html, re.S).group(0)
        self.assertLess(html.index(menu), html.index("</header>"))
        form = re.search(r'<form class="lang-menu__panel".*?</form>', menu, re.S).group(0)
        self.assertIn(f'action="{reverse("set_language")}"', form)
        self.assertIn('method="post"', form)
        self.assertIn("csrfmiddlewaretoken", form)
        codes = re.findall(r'name="language" value="([\w-]+)"', form)
        self.assertEqual(codes, ["en", "uk", "ru", "pl", "de", "es", "fr", "pt-br"])
        shown = re.findall(r'<span aria-hidden="true">([A-Z]{2})</span>', form)
        self.assertEqual(shown, ["EN", "UK", "RU", "PL", "DE", "ES", "FR", "PT"])
        self.assertEqual(form.count('aria-current="true"'), 1)
        self.assertIn('value="en" lang="en" title="English" aria-current="true"', form)
        self.assertIn('aria-label="Language: English"', menu)
        self.assertNotIn("js/language.js", html)

    # The header's theme button: one toggle (light or dark), no "System" option anywhere.
    def test_theme_is_one_toggle_button_with_sun_and_moon(self):
        html = self.page()
        button = re.search(r'<button class="btn btn--quiet btn--icon theme-toggle needs-js".*?</button>', html, re.S).group(0)
        self.assertIn("data-theme-toggle", button)
        self.assertIn('aria-pressed="false"', button)
        self.assertIn("theme-toggle__sun", button)
        self.assertIn("theme-toggle__moon", button)
        self.assertNotIn("data-theme-choice", html)
        self.assertNotIn(">System<", html)
        init = (Path(settings.BASE_DIR) / "static" / "js" / "theme-init.js").read_text()
        self.assertIn('matchMedia("(prefers-color-scheme: dark)")', init)
        self.assertIn('root.setAttribute("data-theme", theme)', init)

    # The footer no longer carries language or theme controls; the phone menu relies on the header buttons.
    def test_footer_and_phone_menu_have_no_language_or_theme_controls(self):
        html = self.page()
        footer = html[html.index('<footer class="site-footer'):]
        for fragment in ("lang-form", "theme-switch", "<select", "data-theme-toggle", "lang-menu"):
            self.assertNotIn(fragment, footer)
        panel = html[html.index('<div class="site-menu__panel">'):html.index("</header>")]
        self.assertNotIn("site-menu__prefs", panel)
        self.assertEqual(html.count('<details class="lang-menu"'), 1)

    # Open the footer in every language.
    def test_every_language_renders_the_footer(self):
        for code, _name in settings.LANGUAGES:
            self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = code
            with self.subTest(language=code):
                found = columns(self.page())
                self.assertEqual(len(found), 3)
                self.assertTrue(all(found.values()))

    # Confirm the footer sits right under the main content.
    def test_landing_footer_is_flush(self):
        self.assertIn('class="site-footer site-footer--flush"', self.page("/"))
