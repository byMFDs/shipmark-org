"""Юридичний оператор з env: Privacy і Terms у 7 мовах називають оператора й адресу, футер — лише назву сайту.

Who runs the site comes from LEGAL_OPERATOR_NAME (default "Shipmark") and LEGAL_CONTACT_EMAIL (default
branding.CONTACT_EMAIL): pages/content.py fills {{ legal_operator_name }} and {{ legal_contact_email }} in
content/*/privacy.md and terms.md. No personal name is part of the site's own text."""
from django.conf import settings
from django.test import TestCase, override_settings

from config import branding
from pages.content import fill_placeholders, load_page

LANGS = [code for code, _name in settings.LANGUAGES]


class LegalOperatorTests(TestCase):
    """Оператор і контакт у юридичних сторінках."""

    # Звіряє типову назву оператора й контакт.
    def test_defaults_are_the_site_name_and_the_contact_address(self):
        with override_settings(LEGAL_OPERATOR_NAME="Shipmark", LEGAL_CONTACT_EMAIL=""):
            self.assertEqual(fill_placeholders("{{ legal_operator_name }}"), "Shipmark")
            self.assertEqual(fill_placeholders("{{ legal_contact_email }}"), branding.CONTACT_EMAIL)

    # Перевіряє назву оператора в Privacy і Terms усіма мовами.
    @override_settings(LEGAL_OPERATOR_NAME="Example Operator Ltd", LEGAL_CONTACT_EMAIL="legal@example.com")
    def test_privacy_and_terms_name_the_operator_in_every_language(self):
        for slug in ("privacy", "terms"):
            for lang in LANGS:
                with self.subTest(page=slug, language=lang):
                    page = load_page(slug, language=lang)
                    self.assertEqual(page["language"], lang)  # every language has its own file
                    self.assertIn("Example Operator Ltd", page["html"])
                    self.assertIn("mailto:legal@example.com", page["html"])
                    self.assertNotIn("{{", page["html"])

    # Перевіряє відсутність оператора в інших місцях навігації.
    @override_settings(LEGAL_OPERATOR_NAME="Example Operator Ltd")
    def test_the_operator_is_not_in_the_footer_or_other_pages(self):
        for url in ("/", "/explore/", "/about/", "/legal/cookies/"):
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), "Example Operator Ltd")
        self.assertContains(self.client.get("/legal/privacy/"), "Example Operator Ltd")

    # Звіряє видалення старої підстановки імені.
    def test_no_content_file_keeps_the_old_placeholder(self):
        for lang in LANGS:
            for slug in ("privacy", "terms"):
                text = (settings.CONTENT_DIR / lang / f"{slug}.md").read_text(encoding="utf-8")
                with self.subTest(language=lang, page=slug):
                    self.assertNotIn("legal_owner_name", text)
                    self.assertIn("{{ legal_operator_name }}", text)
                    self.assertIn("{{ legal_contact_email }}", text)
