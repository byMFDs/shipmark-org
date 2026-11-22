"""Site footer: one grid of link columns, a bottom bar with the copyright and the controls."""
import re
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

    # Check the language form with and without JavaScript.
    def test_language_form_works_without_js_and_submits_on_change_with_js(self):
        html = self.page()
        form = re.search(r'<form class="lang-form".*?</form>', html, re.S).group(0)
        self.assertIn(f'action="{reverse("set_language")}"', form)
        self.assertIn('method="post"', form)
        self.assertIn("csrfmiddlewaretoken", form)
        self.assertIn("data-autosubmit", form)
        self.assertIn('<button class="btn btn--secondary lang-form__submit" type="submit">', form)
        self.assertIn('<label class="visually-hidden" for="footer-language">', form)
        self.assertEqual(form.count("<option"), len(settings.LANGUAGES))
        self.assertIn("js/language.js", html)

    # Check the three states of the theme switch.
    def test_theme_switch_has_three_pressed_state_buttons(self):
        html = self.page()
        switch = re.search(r'<div class="theme-switch needs-js" role="group".*?</div>', html, re.S).group(0)
        self.assertEqual(len(re.findall(r"data-theme-choice=", switch)), 3)
        self.assertEqual(switch.count('aria-pressed="true"'), 1)
        for name in ("System", "Light", "Dark"):  # the name stays in the button even where only the icon shows
            self.assertIn(f'<span class="theme-switch__label">{name}</span>', switch)

    # Confirm the language and theme settings in the mobile menu.
    def test_the_phone_menu_has_its_own_language_and_theme_controls(self):
        html = self.page()
        panel = html[html.index('<div class="site-menu__panel">'):html.index("</header>")]
        self.assertIn('<div class="site-menu__prefs">', panel)
        self.assertIn('<form class="lang-form lang-form--menu"', panel)
        self.assertIn('for="menu-language"', panel)
        self.assertIn('class="theme-switch theme-switch--menu needs-js"', panel)
        self.assertEqual(html.count('id="menu-language"'), 1)
        self.assertEqual(html.count('id="footer-language"'), 1)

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
