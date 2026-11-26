"""Check that visitors and signed-in people see features only when they are available."""
import json
import re
from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from billing.services import grant_manual
from community.models import Board, Thread
from emails.models import EmailOutbox
from emails.outbox import enqueue
from emails.sending import send_due
from news.models import NewsPost
from projects.tests import make_project, make_user

# Match plan terminology with word boundaries and keep everyday words such as German "pro".
BILLING_WORDS = {
    "en": r"pricing|subscriptions?|billing|upgrade",
    "uk": r"тариф\w*|платн\w+ підписк\w*|рахунк\w* за підписк\w*",
    "ru": r"тариф\w*|платн\w+ подписк\w*|оплат\w* подписк\w*",
    "pl": r"cennik\w*|subskrypcj\w*|rozliczeni\w*|abonament\w*",
    "de": r"preisübersicht|preise|abonnements?|abrechnung",
    "es": r"precios|suscripci[oó]n(?:es)?|facturación",
    "fr": r"tarifs?|abonnements? payants?|facturation",
    "pt-br": r"preços|assinaturas?|cobrança",
}
BILLING_PATHS = ("/pricing/", "/settings/billing/", "/settings/portfolio/", "/billing/")
COMMUNITY_PATHS = ("/community/", "/report/thread/", "/report/reply/")


# Find a paid feature mention by label or route in the rendered page.
def billing_trace(html, language):
    english = BILLING_WORDS["en"]
    vocabulary = BILLING_WORDS[language]
    return re.search(rf"\b(?:Pro|(?i:{english}|{vocabulary}))\b", html)


# Check the exact Config Var spellings that enable a feature.
class ConfigFlagTests(SimpleTestCase):
    # Only the documented affirmative values turn a feature on.
    def test_recognized_flag_values(self):
        from config.settings.base import env, env_flag

        name = "SHIPMARK_TEST_PUBLIC_FLAG"
        with patch.object(env, "ENVIRON", {}):
            self.assertFalse(env_flag(name))
            for value in ("true", "True", "TRUE", "1", " yes "):
                with self.subTest(value=value), patch.dict(env.ENVIRON, {name: value}):
                    self.assertTrue(env_flag(name))
            for value in ("", "0", "on", "y", "2", "enabled", "false"):
                with self.subTest(value=value), patch.dict(env.ENVIRON, {name: value}):
                    self.assertFalse(env_flag(name))


# Check both features at their normal site entry points (Pro tools closed: the strictest "no trace" mode).
@override_settings(BILLING_ENABLED=False, COMMUNITY_ENABLED=False, EMAIL_NOTIFICATIONS_ENABLED=False,
                   BILLING_PROVIDER="stripe", PRO_FEATURES_FOR_ALL=False, BILLING_CHECKOUT_OPEN=False)
class PublicFlagTests(TestCase):
    # Prepare public pages and a member who has a saved subscription and community thread.
    @classmethod
    def setUpTestData(cls):
        cls.owner = make_user("flag-owner", profile_accent="lime", show_pro_badge=True, email="owner@example.com")
        cls.member = make_user("flag-member")
        cls.project = make_project(cls.owner)
        cls.thread = Thread.objects.create(board=Board.objects.first(), author=cls.owner, title="How do I publish?",
                                           body="Can I publish a project today?")
        NewsPost.objects.create(title="Product news", slug="product-news", body="The new directory is here.",
                                published_at=timezone.now())
        grant_manual(cls.owner, None, timezone.now() + timedelta(days=3), "", None)

    # Check the public HTML, metadata, canonical links and private owner screens in every language.
    def test_off_has_no_billing_mentions_or_disabled_feature_links(self):
        profile = reverse("accounts:profile", args=[self.owner.username])
        project = self.project.get_absolute_url()
        public = ("/", "/login/", "/explore/", "/explore/?tab=people&q=flag", "/builders/", "/feed/",
                  "/about/", "/how-proof-works/", "/legal/terms/", "/legal/privacy/", "/legal/cookies/",
                  "/news/", "/news/product-news/", "/support/", "/support/sent/", "/robots.txt", "/sitemap.xml",
                  profile, project)
        private = ("/settings/", "/settings/?section=pinned", "/settings/?section=share",
                   "/settings/?section=account", "/settings/insights/", "/settings/delete/", "/new/")
        editor = reverse("projects:edit", args=[self.owner.username, self.project.slug])
        for language, _ in settings.LANGUAGES:
            for user in (None, self.member, self.owner):
                client = Client()
                if user:
                    user.preferred_language = language
                    user.save(update_fields=["preferred_language"])
                    client.force_login(user)
                client.cookies[settings.LANGUAGE_COOKIE_NAME] = language
                paths = public + (private if user else ()) + ((editor,) if user == self.owner else ())
                for path in paths:
                    with self.subTest(language=language, user=user, path=path):
                        response = client.get(path, follow=True)
                        self.assertEqual(response.status_code, 200)
                        html = response.content.decode()
                        match = billing_trace(html, language)
                        self.assertIsNone(match, match[0] if match else "")
                        for disabled_path in (*BILLING_PATHS, *COMMUNITY_PATHS):
                            self.assertNotIn(disabled_path, html)
                        self.assertNotIn("data-accent=", html)
                        self.assertNotIn("data-locked=", html)
                for path in ("/billing/thanks/?lang=ru", "/settings/billing/", "/settings/portfolio/",
                             "/community/rules/?lang=ru", self.thread.get_absolute_url()):
                    with self.subTest(language=language, user=user, path=path):
                        response = client.get(path)
                        self.assertNotContains(response, 'rel="alternate"', status_code=404)
                        self.assertContains(response, f'<html lang="{language}"', status_code=404)

    # Keep personal community records without dead links and hide inactive payment sections.
    def test_export_and_queued_billing_mail_while_off(self):
        from accounts.export import build_export

        kind = EmailOutbox.Kind.BILLING_ACTIVATED
        with self.settings(BILLING_ENABLED=True, EMAIL_NOTIFICATIONS_ENABLED=True):
            row = enqueue(self.owner, kind)
            self.assertIsNotNone(row)
        with self.settings(EMAIL_NOTIFICATIONS_ENABLED=True):
            self.assertIsNone(enqueue(self.owner, kind))
            self.assertEqual(send_due()["sent"], 0)
        data = build_export(self.owner)
        self.assertNotIn("billing", data)
        self.assertNotIn("profile_accent", data["profile"])
        self.assertNotIn("show_pro_badge", data["profile"])
        self.assertEqual(data["email"]["sent"], [])
        self.assertEqual(data["community"]["threads"][0]["title"], self.thread.title)
        self.assertNotIn("/community/", json.dumps(data["community"]))
        self.assertNotIn("community", build_export(self.member))

    # Restore pricing, paid features, links and alternate languages when the switches are on.
    @override_settings(BILLING_ENABLED=True, COMMUNITY_ENABLED=True)
    def test_on_restores_pricing_and_community(self):
        landing = self.client.get("/")
        self.assertContains(landing, 'href="/pricing/"')
        self.assertContains(landing, 'href="/community/"')
        self.assertContains(self.client.get("/pricing/"), 'hreflang="ru"')
        sitemap = self.client.get("/sitemap.xml")
        self.assertContains(sitemap, "/pricing/")
        self.assertContains(sitemap, self.thread.get_absolute_url())
        self.assertContains(self.client.get("/robots.txt"), "Disallow: /community/notifications/")
        self.client.force_login(self.owner)
        self.assertContains(self.client.get("/settings/"), "/settings/billing/")
        self.assertContains(self.client.get(reverse("accounts:profile", args=[self.owner.username])), 'data-accent="lime"')
        self.assertEqual(self.client.get("/settings/portfolio/").status_code, 200)


# Pro tools open to everyone while subscriptions are off (the production default): tools without any Pro wording.
@override_settings(BILLING_ENABLED=False, COMMUNITY_ENABLED=False, BILLING_PROVIDER="stripe", PRO_FEATURES_FOR_ALL=True,
                   BILLING_CHECKOUT_OPEN=False)
class ProToolsOpenFlagTests(TestCase):
    # Prepare a member who chose an accent and the Pro mark but never paid.
    @classmethod
    def setUpTestData(cls):
        cls.member = make_user("open-member", profile_accent="lime", show_pro_badge=True)
        make_project(cls.member)

    # Public and private pages offer the tools, never a price, a payment link or the purple Pro mark.
    def test_open_tools_without_payment_traces(self):
        profile = reverse("accounts:profile", args=[self.member.username])
        guest = Client()
        for path in ("/", "/explore/", "/builders/", profile, "/sitemap.xml", "/robots.txt"):
            with self.subTest(path=path):
                html = guest.get(path).content.decode()
                self.assertIsNone(billing_trace(html, "en"))
                self.assertNotIn("/pricing/", html)
        self.client.force_login(self.member)
        self.assertContains(self.client.get(profile), 'data-accent="lime"')
        self.assertNotContains(self.client.get(profile), "pro-badge")
        for path in ("/settings/", "/settings/?section=share", "/settings/?section=pinned", "/settings/insights/",
                     "/settings/portfolio/"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                for fragment in ("/pricing/", "/settings/billing/", "Available with Pro", "data-locked="):
                    self.assertNotContains(response, fragment)
