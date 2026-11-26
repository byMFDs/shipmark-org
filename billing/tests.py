"""Tests of the payment cycle, access rules, price matching and provider signatures."""
import hashlib
import hmac
import json
import time
from datetime import timedelta
from io import StringIO
from unittest.mock import Mock, patch

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.core import signing
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from accounts.features import FREE_FEATURES, PRO_FEATURES, can_use, pinned_limit
from accounts.models import PinnedProject
from emails.models import EmailOutbox
from moderation.models import AuditLog
from pages.content import load_page
from projects.tests import make_project, make_user

from . import pricing, services
from .models import BillingEvent, OpenCheckout, Plan, Subscription
from .providers import fake
from .providers.base import Price, ProviderError
from .providers.paddle import PaddleProvider
from .providers.stripe import StripeProvider


# Check the switched-off mode with Pro tools closed (PRO_FEATURES_FOR_ALL=False), even for an account with a saved Pro.
@override_settings(BILLING_ENABLED=False, BILLING_PROVIDER="stripe", PRO_FEATURES_FOR_ALL=False)
class BillingOffTests(TestCase):
    # Every payment URL returns 404 before sign-in and the CSRF check; Pricing and checkout lead to "coming soon".
    def test_routes_are_404_for_get_and_post(self):
        browser = Client(enforce_csrf_checks=True)
        paths = ("/billing/thanks/", "/billing/portal/", "/billing/cancel/",
                 "/billing/webhook/stripe/", "/billing/fake/portal/", "/settings/billing/", "/settings/portfolio/")
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(browser.get(path).status_code, 404)
                self.assertEqual(browser.post(path).status_code, 404)
        self.assertContains(browser.get("/pricing/"), 'href="/billing/coming-soon/"')
        self.assertRedirects(browser.get("/billing/checkout/"), "/billing/coming-soon/")
        self.assertFalse(BillingEvent.objects.exists())

    # Ordinary pages show no Pro links, marks, accents or legal text.
    @patch("billing.providers.get_provider", side_effect=AssertionError("Billing is off"))
    def test_no_site_trace_even_with_existing_pro(self, provider):
        user = make_user("no-trace", profile_accent="lime")
        services.grant_manual(user, None, timezone.now() + timedelta(days=3), "", None)
        for path in ("/", "/explore/", "/builders/", "/sitemap.xml"):
            with self.subTest(path=path):
                self.assertNotContains(self.client.get(path), "/pricing/")
        self.client.force_login(user)
        for path in ("/feed/", "/settings/", "/settings/?section=pinned", "/settings/?section=share", "/settings/insights/",
                     "/u/no-trace/", "/legal/terms/", "/legal/privacy/"):
            with self.subTest(path=path):
                response = self.client.get(path)
                for fragment in ('/pricing/', '/settings/billing/', 'Shipmark Pro', 'Available with Pro', 'data-accent='):
                    self.assertNotContains(response, fragment)
        with self.assertNumQueries(0):
            self.assertFalse(any(can_use(user, feature) for feature in PRO_FEATURES))
        call_command("billing_maintenance")
        provider.assert_not_called()

    # Keep the picker out of the profile form and ignore a posted paid accent when billing is off.
    def test_accent_is_hidden_with_billing_off(self):
        user = make_user("accent-off", profile_accent="teal")
        self.client.force_login(user)
        settings_url = reverse("accounts:settings")
        self.assertNotContains(self.client.get(settings_url), "accent-title")
        self.assertRedirects(self.client.post(settings_url, {"section": "profile", "profile_accent": "lime"}),
                             settings_url)
        user.refresh_from_db()
        self.assertEqual(user.profile_accent, "teal")


# Exercise fake through the same URLs, signatures, models and templates as a real payment.
@override_settings(DEBUG=True, BILLING_ENABLED=True, BILLING_PROVIDER="fake", EMAIL_NOTIFICATIONS_ENABLED=True,
                   PRO_FEATURES_FOR_ALL=False, BILLING_CHECKOUT_OPEN=True)
class FakeBillingTests(TestCase):
    # Create confirmed prices and an account without a subscription.
    def setUp(self):
        cache.clear()
        self.owner = make_user("payer", email="payer@example.com")
        self.client.force_login(self.owner)
        self.plan = Plan.objects.create(code="pro", monthly_amount=900, yearly_amount=9000)
        pricing.sync_plan(self.plan)
        self.plan.refresh_from_db()

    # Send a test webhook with the given date, id and event body.
    def send(self, event_id, kind, data, when=None, signature=None):
        body = json.dumps({"id": event_id, "type": kind, "kind": kind, "data": data,
                           "created": (when or timezone.now()).isoformat()}).encode()
        return self.client.post(reverse("billing:webhook", args=["fake"]), data=body, content_type="application/json",
                                headers={fake.HEADER: fake.sign(body) if signature is None else signature})

    # Check out the chosen period through the signed offer from the page.
    def start(self, period="month"):
        response = self.client.get(reverse("billing:pricing"), {"period": period})
        self.assertContains(response, "/pricing/")
        return self.client.post(reverse("billing:checkout"), {"offer": response.context["offer"]["token"]})

    # Give free accounts a link for each locked card and reject a forced choice on the server.
    def test_free_profile_accent_cards_are_locked(self):
        url = reverse("accounts:settings")
        response = self.client.get(url)
        self.assertContains(response, 'type="radio" name="profile_accent"', count=1)
        self.assertContains(response, 'class="settings-choice settings-choice--locked" href="/pricing/"', count=5)
        response = self.client.post(url, {"section": "profile", "profile_accent": "lime"})
        self.assertFormError(response.context["form"], "profile_accent", "Available with Pro")
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.profile_accent, "")

    # Save a paid palette and allow the owner to return to the standard accent.
    def test_pro_profile_accent_can_be_saved_and_cleared(self):
        services.grant_manual(self.owner, self.plan, timezone.now() + timedelta(days=3), "", None)
        url = reverse("accounts:settings")
        self.assertContains(self.client.get(url), 'type="radio" name="profile_accent"', count=6)
        for selected in ("ink", ""):
            self.assertRedirects(self.client.post(url, {"section": "profile", "profile_accent": selected}), url)
            self.owner.refresh_from_db()
            self.assertEqual(self.owner.profile_accent, selected)

    # Check the price, a repeated POST, delayed confirmation, renewal, cancellation and emails.
    def test_fake_purchase_lifecycle_from_browser(self):
        checkout = self.start()
        self.assertEqual(checkout.status_code, 303)
        self.assertEqual(self.start()["Location"], checkout["Location"])
        self.assertEqual(OpenCheckout.objects.filter(user=self.owner).count(), 1)
        self.assertContains(self.client.get(checkout["Location"]), "$9")
        response = self.client.post(checkout["Location"], {"action": "pay_later"}, follow=True)
        self.assertContains(response, "Activating…")
        self.assertFalse(Subscription.objects.exists())
        self.client.post(reverse("billing:fake_portal"), {"action": "deliver_pending"})
        sub = Subscription.objects.get(user=self.owner)
        self.assertEqual(sub.amount, 900)
        self.assertEqual(sub.period, "month")
        self.assertTrue(sub.grants_pro())
        self.assertFalse(OpenCheckout.objects.filter(user=self.owner).exists())
        self.assertContains(self.client.get(reverse("billing:thanks")), "Pro is on. Thank you.")
        self.assertEqual(self.client.post(reverse("billing:portal"))["Location"], reverse("billing:fake_portal"))
        portal = reverse("billing:fake_portal")
        for action, status in (("fail", "past_due"), ("recover", "active"), ("renew", "active"), ("cancel", "active")):
            self.client.post(portal, {"action": action})
            sub.refresh_from_db()
            self.assertEqual(sub.status, status)
        self.assertTrue(sub.cancel_at_period_end)
        self.assertGreater(sub.current_period_end, timezone.now() + timedelta(days=50))
        self.client.post(portal, {"action": "end"})
        self.assertEqual(set(EmailOutbox.objects.values_list("kind", flat=True)), {
            EmailOutbox.Kind.BILLING_ACTIVATED, EmailOutbox.Kind.BILLING_PAYMENT_FAILED, EmailOutbox.Kind.BILLING_ENDED,
        })

    # An old offer, a changed body or someone else's CSRF form cannot be paid.
    def test_offer_and_csrf_bind_the_checkout(self):
        path = reverse("billing:checkout")
        token = pricing.offer_token(self.plan, "fake", "year")
        self.plan.yearly_amount = 9600
        self.plan.save(update_fields=["yearly_amount"])
        pricing.sync_plan(self.plan)
        for old in (token, token + "broken", ""):
            self.assertRedirects(self.client.post(path, {"offer": old}), reverse("billing:pricing"))
        self.assertFalse(OpenCheckout.objects.exists())
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.owner)
        self.assertEqual(browser.post(path, {"offer": token}).status_code, 403)
        self.assertContains(self.client.get(reverse("billing:pricing")), "$96")

    # A price changed in the dashboard does not open checkout even with a valid signed offer.
    def test_live_provider_mismatch_blocks_checkout(self):
        price_id = self.plan.price_id("fake", "month")
        with patch.object(fake.FakeProvider, "read_price", return_value=Price(price_id, 950, "usd", "month")):
            self.assertRedirects(self.start(), reverse("billing:pricing") + "?period=month")
        self.assertFalse(OpenCheckout.objects.exists())

    # The signature is checked before the log; a repeated delivery does not repeat the audit or the email.
    def test_webhook_signature_and_single_delivery(self):
        data = fake.new_subscription_data(self.owner, self.plan, "year", "cus_good")
        self.assertEqual(self.send("evt_auth", "subscription", data, signature="t=1,v1=no").status_code, 400)
        self.assertFalse(BillingEvent.objects.exists())
        self.assertEqual(self.send("evt_auth", "subscription", data).json()["results"], ["processed"])
        self.assertEqual(self.send("evt_auth", "subscription", data).json()["results"], ["duplicate"])
        self.assertEqual(BillingEvent.objects.get().attempts, 1)
        self.assertEqual(EmailOutbox.objects.filter(kind=EmailOutbox.Kind.BILLING_ACTIVATED).count(), 1)
        self.assertEqual(AuditLog.objects.filter(action="billing.subscription.active").count(), 1)

    # An event that came before the subscription was created can be delivered again, and an old state does not roll back a new one.
    def test_out_of_order_and_retry(self):
        now = timezone.now()
        data = fake.new_subscription_data(self.owner, self.plan, "month", "cus_order")
        early = now - timedelta(seconds=10)
        self.assertEqual(self.send("evt_fail", "payment_failed", data, now).status_code, 500)
        self.assertEqual(BillingEvent.objects.get(event_id="evt_fail").status, "failed")
        self.assertEqual(self.send("evt_start", "subscription", data, early).status_code, 200)
        self.assertEqual(self.send("evt_fail", "payment_failed", data, now).status_code, 200)
        self.assertEqual(BillingEvent.objects.get(event_id="evt_fail").attempts, 2)
        self.assertEqual(self.send("evt_stale", "subscription", data, early).json()["results"], ["stale"])
        self.assertEqual(Subscription.objects.get().status, "past_due")
        self.assertEqual(Subscription.objects.get().grace_until, now + timedelta(days=7))

    # An SQL error rolls back applying the event and leaves it available for a retry.
    def test_database_error_does_not_break_event_retry(self):
        data = fake.new_subscription_data(self.owner, self.plan, "month", "cus_retry")

        # Reproduce the real uniqueness constraint in the handler's savepoint.
        def conflict(*_args):
            BillingEvent.objects.create(provider="fake", event_id="evt_sql")

        with patch.object(services, "apply_event", side_effect=conflict):
            self.assertEqual(self.send("evt_sql", "subscription", data).status_code, 500)
        self.assertEqual(BillingEvent.objects.get().error, "IntegrityError")
        self.assertEqual(self.send("evt_sql", "subscription", data).status_code, 200)
        self.assertEqual(BillingEvent.objects.get().status, "processed")

    # A foreign price gives no Pro; a refund by customer without a subscription number does not touch it.
    def test_refund_targets_the_exact_subscription(self):
        data = fake.new_subscription_data(self.owner, self.plan, "month", "cus_refund")
        self.assertEqual(self.send("evt_foreign", "subscription", {**data, "price": "other_price"}).json()["results"], ["ignored"])
        self.send("evt_activate", "subscription", data)
        blob = {"customer": "cus_refund", "refund_full": True}
        self.assertEqual(self.send("evt_unknown", "refund", blob).json()["results"], ["ignored"])
        self.assertTrue(Subscription.objects.get().grants_pro())
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.send("evt_refund", "refund", {**blob, "id": data["id"]}).status_code, 200)
        self.assertEqual(self.send("evt_late", "subscription", data).json()["results"], ["stale"])
        self.assertFalse(Subscription.objects.get().grants_pro())

    # An error during an update keeps the old prices. An inactive price is hidden after reconciliation.
    def test_price_push_failure_and_read_back(self):
        original = self.plan.confirmed_for("fake")
        self.plan.monthly_amount = 1100
        self.plan.save(update_fields=["monthly_amount"])
        with patch.object(fake.FakeProvider, "create_price", side_effect=ProviderError("declined")):
            with self.assertRaises(ProviderError):
                pricing.sync_plan(self.plan)
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.confirmed_for("fake"), original)
        with patch.object(fake.FakeProvider, "read_price", return_value=Price("wrong_id", 900, "usd", "year")):
            self.assertFalse(pricing.read_back(self.plan)[0])
        self.plan.refresh_from_db()
        self.assertIsNone(self.plan.confirmed_for("fake"))

    # Check every free feature and the return of the styling after manual Pro.
    def test_free_features_and_pro_downgrade(self):
        self.assertEqual(FREE_FEATURES, {"verification", "hallmarks", "hallmark_history", "discover_listing",
                         "builders_listing", "ranking", "contact", "insights_this_week", "pinned_projects_3",
                         "badge_classic", "data_export"})
        for viewer in (self.owner, AnonymousUser()):
            with self.assertNumQueries(0):
                self.assertTrue(all(can_use(viewer, feature) for feature in FREE_FEATURES))
        self.assertEqual(pinned_limit(self.owner), 3)
        self.owner.profile_accent = "teal"
        self.owner.save(update_fields=["profile_accent"])
        profile_url = reverse("accounts:profile", args=[self.owner.username])
        self.assertContains(self.client.get(reverse("accounts:portfolio")), "Available with Pro")
        grant = services.grant_manual(self.owner, self.plan, timezone.now() + timedelta(days=10), "test", None)
        self.assertContains(self.client.get("/settings/?section=pinned"), "Up to 10 of your published projects")
        for number in range(5):
            project = make_project(self.owner, f"Example {number}")
            PinnedProject.objects.create(user=self.owner, project=project, order=number)
        self.assertEqual(len(self.client.get(profile_url).context["pinned"]), 5)
        self.assertContains(self.client.get(profile_url), 'data-accent="teal"')
        printable = self.client.get(reverse("accounts:portfolio"))
        self.assertContains(printable, "Save as PDF")
        self.assertNotContains(printable, self.owner.email)
        self.assertTrue(services.revoke_manual(grant, None))
        self.assertContains(self.client.get("/settings/?section=pinned"), "Up to 3 of your published projects")
        self.assertEqual(len(self.client.get(profile_url).context["pinned"]), 3)
        self.assertNotContains(self.client.get(profile_url), 'data-accent="teal"')
        self.assertContains(self.client.get(reverse("accounts:portfolio")), "Available with Pro")
        self.assertEqual(PinnedProject.objects.filter(user=self.owner).count(), 5)
        self.assertEqual(AuditLog.objects.filter(action__startswith="billing.manual.").count(), 2)
        services.grant_manual(self.owner, self.plan, timezone.now() + timedelta(days=10), "renewed", None)
        self.assertEqual(len(self.client.get(profile_url).context["pinned"]), 5)
        self.assertContains(self.client.get(profile_url), 'data-accent="teal"')

    # A public project with the slug portfolio stays available, and the PDF uses the current owner.
    def test_pdf_never_conflicts_with_a_project_slug(self):
        project = make_project(self.owner, "Portfolio")
        self.assertEqual(self.client.get(project.get_absolute_url()).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("accounts:portfolio")).status_code, 302)

    # A new Terms version does not block managing or cancelling the current subscription.
    def test_billing_management_stays_open_when_terms_change(self):
        data = fake.new_subscription_data(self.owner, self.plan, "month", "cus_old_terms")
        self.send("evt_old_terms", "subscription", data)
        self.owner.terms_version_accepted = "2025-01-01"
        self.owner.save(update_fields=["terms_version_accepted"])
        self.assertEqual(self.client.get(reverse("billing:settings")).status_code, 200)
        self.assertEqual(self.client.post(reverse("billing:portal")).status_code, 303)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.client.post(reverse("billing:cancel")), reverse("billing:settings"))
        self.assertTrue(Subscription.objects.get(user=self.owner).cancel_at_period_end)

    # Deletion also turns on the protection for a payment not yet confirmed locally.
    def test_deletion_waits_for_provider_and_exports_metadata(self):
        self.start()
        from accounts.export import build_export

        self.assertIsNotNone(build_export(self.owner)["billing"]["open_checkout"])
        with patch.object(fake.FakeProvider, "expire_checkout", side_effect=ProviderError("unavailable")):
            response = self.client.post(reverse("accounts:delete"), {"confirm": self.owner.username})
        self.assertContains(response, "Your subscription could not be cancelled")
        self.assertTrue(OpenCheckout.objects.filter(user=self.owner).exists())
        self.client.post(reverse("accounts:delete"), {"confirm": self.owner.username})
        self.assertFalse(OpenCheckout.objects.exists())

    # A manual grant is available to a superuser, and expiry works from the command.
    def test_admin_grant_and_expiry(self):
        admin = make_user("billing-admin", is_superuser=True, is_staff=True)
        staff = make_user("billing-staff", is_staff=True)
        path = reverse("admin:billing_subscription_add")
        self.client.force_login(staff)
        self.assertEqual(self.client.get(path).status_code, 403)
        self.client.force_login(admin)
        response = self.client.post(path, {"user": self.owner.pk, "plan": self.plan.pk, "note": "test grant",
                                           "current_period_end_0": "2099-01-01", "current_period_end_1": "12:00:00"})
        self.assertEqual(response.status_code, 302)
        sub = Subscription.objects.get()
        self.assertEqual(sub.granted_by, admin)
        self.assertContains(self.client.get(reverse("admin:billing_plan_change", args=[self.plan.pk])), "Confirmed by the provider")
        Subscription.objects.filter(pk=sub.pk).update(current_period_end=timezone.now() - timedelta(days=1))
        call_command("billing_maintenance")
        sub.refresh_from_db()
        self.assertEqual(sub.status, "expired")

    # Every legal fragment and anchor is present in each language with no unprocessed placeholders.
    def test_billing_legal_snippets_are_localized(self):
        for code in ("en", "uk", "pl", "de", "es", "fr", "pt-br"):
            with self.subTest(code=code), translation.override(code):
                terms = load_page("terms")["html"]
                privacy = load_page("privacy")["html"]
                self.assertIn('id="pro"', terms)
                self.assertIn('id="refunds"', terms)
                self.assertIn('id="billing-privacy"', privacy)
                self.assertNotIn("{{", terms + privacy)
                self.assertIn('href="/support/"', terms)


# Check the adapter protocol without real money or network.
class ProviderTests(TestCase):
    # The browser can go only to the fixed payment domain of the chosen provider.
    @override_settings(BILLING_ENABLED=True, BILLING_PROVIDER="stripe")
    def test_redirect_rejects_unrelated_and_ambiguous_hosts(self):
        from .views import _provider_redirect

        for url in ("https://example.invalid/?next=checkout.stripe.com", "https://checkout.stripe.com@example.invalid/",
                    "https://checkout.stripe.com:8080/", "https://[broken"):
            with self.subTest(url=url):
                self.assertEqual(_provider_redirect(url).status_code, 400)
        self.assertEqual(_provider_redirect("https://checkout.stripe.com/test").status_code, 303)

    # Both providers accept the real HMAC format and reject a changed body before the log.
    @override_settings(STRIPE_WEBHOOK_SECRET="stripe-test-secret", PADDLE_WEBHOOK_SECRET="paddle-test-secret",
                       BILLING_ENABLED=True)
    def test_provider_signatures(self):
        timestamp = int(time.time())
        now = timezone.now().isoformat()
        stripe_body = json.dumps({"id": "evt_stripe", "type": "invoice.created", "created": timestamp}).encode()
        paddle_body = json.dumps({"event_id": "evt_paddle", "event_type": "transaction.created", "occurred_at": now}).encode()
        for provider, header, secret, separator, prefix, body, adapter in (
            ("stripe", "Stripe-Signature", b"stripe-test-secret", ".", "t={ts},v1={digest}", stripe_body, StripeProvider),
            ("paddle", "Paddle-Signature", b"paddle-test-secret", ":", "ts={ts};h1={digest}", paddle_body, PaddleProvider),
        ):
            with self.subTest(provider=provider), override_settings(BILLING_PROVIDER=provider):
                path = reverse("billing:webhook", args=[provider])
                signed = hmac.new(secret, f"{timestamp}{separator}".encode() + body, hashlib.sha256).hexdigest()
                headers = {header: prefix.format(ts=timestamp, digest=signed)}
                self.assertEqual(self.client.post(path, body + b" ", content_type="application/json", headers=headers).status_code, 400)
                self.assertFalse(BillingEvent.objects.filter(provider=provider).exists())
                self.assertEqual(len(adapter().parse_webhook(body, headers)), 1)
                self.assertEqual(self.client.post(path, body, content_type="application/json", headers=headers).status_code, 200)

    # Fake never opens payment routes outside DEBUG: Pricing is the preview and checkout leads to "coming soon".
    @override_settings(BILLING_ENABLED=True, BILLING_PROVIDER="fake", DEBUG=False, BILLING_CHECKOUT_OPEN=True)
    def test_fake_is_disabled_in_production(self):
        self.assertIn("preview", self.client.get(reverse("billing:pricing")).context)
        self.assertRedirects(self.client.post(reverse("billing:checkout")), reverse("billing:coming_soon"))
        self.assertEqual(self.client.get("/billing/fake/portal/").status_code, 404)
        self.assertEqual(self.client.post(reverse("billing:webhook", args=["fake"])).status_code, 404)

    # Prepare a confirmed plan for the provider request test.
    def provider_plan(self, provider):
        return Plan.objects.create(code="pro", monthly_amount=900, yearly_amount=9000,
                                   provider_price_ids={provider: {"month": "pri_month", "year": "pri_year"}},
                                   confirmed={provider: {"month": 900, "year": 9000, "currency": "usd"}})

    # Stripe creates checkout with the form's price and currency, without localisation or promo codes.
    @override_settings(STRIPE_AUTOMATIC_TAX=True)
    def test_stripe_checkout_checks_what_stripe_will_charge(self):
        user, plan = make_user("stripe-buyer"), self.provider_plan("stripe")
        provider = StripeProvider()
        provider._client = Mock()
        sessions = provider.client.v1.checkout.sessions
        sessions.create.return_value = {"id": "cs_test", "url": "https://checkout.stripe.com/test",
                                         "amount_total": 900, "currency": "usd"}
        options = dict(user=user, plan=plan, period="month", customer_id="", success_url="https://shipmark.org/billing/thanks/",
                       cancel_url="https://shipmark.org/pricing/")
        self.assertEqual(provider.create_checkout(**options).id, "cs_test")
        params, = sessions.create.call_args.args
        self.assertEqual(params["line_items"], [{"price": "pri_month", "quantity": 1}])
        self.assertFalse(params["adaptive_pricing"]["enabled"])
        self.assertFalse(params["allow_promotion_codes"])
        self.assertTrue(params["automatic_tax"]["enabled"])
        sessions.create.return_value["amount_total"] = 999
        with self.assertRaises(ProviderError):
            provider.create_checkout(**options)
        sessions.expire.assert_called_once_with("cs_test")

    # Paddle checks the settings and inserts the fixed transaction into Hosted Checkout.
    @override_settings(PADDLE_CHECKOUT_URL="https://sandbox.pay.paddle.io/checkout/test")
    def test_paddle_checkout_uses_the_verified_transaction_total(self):
        user, plan = make_user("paddle-buyer"), self.provider_plan("paddle")
        provider = PaddleProvider()
        options = dict(user=user, plan=plan, period="year", customer_id="", success_url="", cancel_url="")
        transaction = {"id": "txn_test", "currency_code": "USD", "details": {"totals": {"total": "9000"}},
                       "checkout": {"url": "https://shipmark.org/embedded-payment"}}
        with patch.object(provider, "_request", side_effect=[{"EUR": {"enabled": False}},
                                                            {"discounts_enabled": False}, transaction]) as request:
            session = provider.create_checkout(**options)
        self.assertEqual(session.url, "https://sandbox.pay.paddle.io/checkout/test?transaction_id=txn_test")
        self.assertEqual(request.call_args.args[2]["items"], [{"price_id": "pri_year", "quantity": 1}])
        transaction["details"]["totals"]["total"] = "9120"
        with patch.object(provider, "_request", side_effect=[{"EUR": {"enabled": False}},
                                                            {"discounts_enabled": False}, transaction]):
            with self.assertRaises(ProviderError):
                provider.create_checkout(**options)

    # The admin form requires explicit confirmation of a sharp amount change.
    def test_admin_price_change_requires_confirmation(self):
        from .admin import PlanForm

        plan = self.provider_plan("stripe")
        fields = {"code": "pro", "name": plan.name, "currency": "usd", "monthly_amount": 90000,
                  "yearly_amount": 9000, "order": 0}
        self.assertIn("confirm_big_change", PlanForm(fields, instance=plan).errors)
        self.assertTrue(PlanForm({**fields, "confirm_big_change": True}, instance=plan).is_valid())


# The local demo command takes prices the way people type them (9.99), never in cents.
@override_settings(DEBUG=True, BILLING_ENABLED=True, BILLING_PROVIDER="fake", BILLING_CURRENCY="usd")
class SeedFakeBillingTests(TestCase):
    # The command works only on a local SQLite database (it refuses PostgreSQL on purpose).
    def setUp(self):
        from django.db import connection
        if connection.vendor != "sqlite":
            self.skipTest("seed_fake_billing runs only on SQLite.")

    # Default demo prices are 9.99 a month and 99.90 a year, stored as 999 and 9990 cents.
    def test_default_prices_are_plain_amounts(self):
        call_command("seed_fake_billing", stdout=StringIO())
        plan = Plan.objects.get(code="pro")
        self.assertEqual((plan.monthly_amount, plan.yearly_amount), (999, 9990))
        self.assertTrue(plan.price_id("fake", "month") and plan.price_id("fake", "year"))

    # A comma works like a dot, the same as in the admin form.
    def test_custom_prices_accept_dot_or_comma(self):
        call_command("seed_fake_billing", month="4,99", year="49.90", stdout=StringIO())
        plan = Plan.objects.get(code="pro")
        self.assertEqual((plan.monthly_amount, plan.yearly_amount), (499, 4990))

    # Text, zero and too many decimals are refused with a clear message and create nothing.
    def test_invalid_prices_are_refused(self):
        for month in ("abc", "0", "9.999"):
            with self.subTest(month=month), self.assertRaises(CommandError):
                call_command("seed_fake_billing", month=month, stdout=StringIO())
        self.assertFalse(Plan.objects.exists())


# Pro tools free for every signed-in person (PRO_FEATURES_FOR_ALL) and "coming soon" for every Pro button.
@override_settings(BILLING_ENABLED=False, BILLING_PROVIDER="stripe", PRO_FEATURES_FOR_ALL=True)
class ProForEveryoneTests(TestCase):
    # A member without any subscription.
    def setUp(self):
        self.member = make_user("everyone", email="everyone@example.com")

    # Every Pro tool works without a subscription; the paid marks and guests stay out.
    def test_feature_available_without_subscription(self):
        from accounts.features import STATUS_MARKS

        self.assertFalse(Subscription.objects.exists())
        for feature in PRO_FEATURES - STATUS_MARKS:
            with self.subTest(feature=feature):
                self.assertTrue(can_use(self.member, feature))
                self.assertFalse(can_use(AnonymousUser(), feature))
        for feature in STATUS_MARKS:
            self.assertFalse(can_use(self.member, feature))
        self.assertEqual(pinned_limit(self.member), 10)
        self.client.force_login(self.member)
        self.assertContains(self.client.get(reverse("accounts:portfolio")), "Save as PDF")
        self.assertContains(self.client.get("/settings/?section=pinned"), "Up to 10 of your published projects")
        url = reverse("accounts:settings")
        self.assertContains(self.client.get(url), 'type="radio" name="profile_accent"', count=6)
        self.assertRedirects(self.client.post(url, {"section": "profile", "profile_accent": "lime"}), url)
        self.member.refresh_from_db()
        self.assertEqual(self.member.profile_accent, "lime")
        self.assertContains(self.client.get(reverse("accounts:profile", args=[self.member.username])), 'data-accent="lime"')

    # The Pro mark next to a name appears only for someone who really has Pro.
    @override_settings(DEBUG=True, BILLING_ENABLED=True, BILLING_PROVIDER="fake")
    def test_pro_badge_only_for_real_subscribers(self):
        self.member.show_pro_badge = True
        self.member.save(update_fields=["show_pro_badge"])
        profile = reverse("accounts:profile", args=[self.member.username])
        self.assertNotContains(self.client.get(profile), 'class="pro-badge"')
        services.grant_manual(self.member, None, timezone.now() + timedelta(days=3), "", None)
        self.assertContains(self.client.get(profile), 'class="pro-badge"')

    # Every "Get Pro" button on Pricing leads to the "coming soon" page, which says the tools are free.
    def test_buy_button_goes_to_coming_soon_page(self):
        for user in (None, self.member):
            if user:
                self.client.force_login(user)
            pricing_page = self.client.get(reverse("billing:pricing"))
            self.assertContains(pricing_page, 'href="/billing/coming-soon/"')
            self.assertNotContains(pricing_page, 'action="/billing/checkout/"')
            soon = self.client.get(reverse("billing:coming_soon"))
            self.assertContains(soon, "Subscriptions are coming soon")
            self.assertContains(soon, "every Pro tool is free")
            self.assertContains(soon, '<meta name="robots" content="noindex">')
            self.assertEqual(soon["X-Robots-Tag"], "noindex")

    # Checkout opens nothing while billing is off: no provider call, no checkout row, no subscription.
    @patch("billing.providers.get_provider", side_effect=AssertionError("Billing is off"))
    def test_checkout_blocked_when_billing_off(self, provider):
        browser = Client(enforce_csrf_checks=False)
        browser.force_login(self.member)
        for method in (browser.get, browser.post):
            response = method(reverse("billing:checkout"), {"offer": "anything"})
            self.assertRedirects(response, reverse("billing:coming_soon"))
        provider.assert_not_called()
        self.assertFalse(OpenCheckout.objects.exists())
        self.assertFalse(Subscription.objects.exists())

    # With checkout opened on purpose, "coming soon" steps aside for the real Pricing page and its test purchase.
    @override_settings(DEBUG=True, BILLING_ENABLED=True, BILLING_PROVIDER="fake", BILLING_CHECKOUT_OPEN=True)
    def test_coming_soon_redirects_while_billing_is_on(self):
        self.assertRedirects(self.client.get(reverse("billing:coming_soon")), reverse("billing:pricing"),
                             fetch_redirect_response=False)


# The opt-in test purchase still starts while every Pro tool is open to everyone.
@override_settings(DEBUG=True, BILLING_ENABLED=True, BILLING_PROVIDER="fake", PRO_FEATURES_FOR_ALL=True,
                   BILLING_CHECKOUT_OPEN=True)
class TestPurchaseWithOpenToolsTests(TestCase):
    # A member without Pro, and a plan with confirmed fake prices.
    def setUp(self):
        cache.clear()
        self.member = make_user("open-buyer", email="open-buyer@example.com")
        self.client.force_login(self.member)
        self.plan = Plan.objects.create(code="pro", monthly_amount=900, yearly_amount=9000)
        pricing.sync_plan(self.plan)

    # Pricing shows the real price and checkout opens the fake provider's page.
    def test_checkout_still_opens_the_fake_payment_page(self):
        page = self.client.get(reverse("billing:pricing"), {"period": "month"})
        self.assertNotIn("preview", page.context)
        self.assertContains(page, 'action="/billing/checkout/"')
        response = self.client.post(reverse("billing:checkout"), {"offer": page.context["offer"]["token"]})
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response["Location"].startswith("/billing/fake/checkout/"))


# Billing on with the fake provider (the local .env case) but checkout not opened: nobody reaches a payment page.
# BILLING_CHECKOUT_OPEN is deliberately not overridden here: these tests check the default.
@override_settings(DEBUG=True, BILLING_ENABLED=True, BILLING_PROVIDER="fake")
class CheckoutClosedByDefaultTests(TestCase):
    # A signed-in member and a plan with confirmed fake prices, as on a developer's machine.
    def setUp(self):
        cache.clear()
        self.member = make_user("closed-buyer", email="closed-buyer@example.com")
        self.client.force_login(self.member)
        self.plan = Plan.objects.create(code="pro", monthly_amount=900, yearly_amount=9000)
        pricing.sync_plan(self.plan)
        self.plan.refresh_from_db()

    # The default is closed.
    def test_checkout_is_closed_by_default(self):
        self.assertFalse(settings.BILLING_CHECKOUT_OPEN)

    # Pricing offers "Get Pro" as a link to "coming soon", with no payment form; that page opens and is noindex.
    def test_get_pro_leads_to_coming_soon(self):
        for period in ("month", "year"):
            page = self.client.get(reverse("billing:pricing"), {"period": period})
            self.assertContains(page, 'href="/billing/coming-soon/">Get Pro</a>')
            self.assertNotContains(page, 'action="/billing/checkout/"')
        soon = self.client.get(reverse("billing:coming_soon"))
        self.assertContains(soon, "Subscriptions are coming soon")
        self.assertEqual(soon["X-Robots-Tag"], "noindex")

    # The checkout address and both pretend pages redirect (302), even with a valid offer or a signed fake link.
    def test_checkout_urls_never_show_the_fake_provider(self):
        offer = pricing.offer_token(self.plan, "fake", "year")
        token = signing.dumps({"u": self.member.pk, "offer": offer, "id": "x"}, salt=fake.CHECKOUT_SALT)
        urls = (reverse("billing:checkout"), reverse("billing:fake_checkout", args=[token]), reverse("billing:fake_portal"))
        for url in urls:
            for method in (self.client.get, self.client.post):
                with self.subTest(url=url, method=method.__name__):
                    response = method(url, {"offer": offer, "action": "pay"})
                    self.assertRedirects(response, reverse("billing:coming_soon"))
        self.assertFalse(OpenCheckout.objects.exists())
        self.assertFalse(Subscription.objects.exists())

    # "See Pro" in Settings → Billing and the locked choices point to "coming soon" too.
    @override_settings(PRO_FEATURES_FOR_ALL=False)
    def test_see_pro_and_locked_choices_lead_to_coming_soon(self):
        billing_page = self.client.get(reverse("billing:settings"))
        self.assertContains(billing_page, 'href="/billing/coming-soon/"')
        self.assertNotContains(billing_page, 'href="/pricing/">See Pro')
        profile_settings = self.client.get(reverse("accounts:settings"))
        self.assertContains(profile_settings, 'settings-choice--locked" href="/billing/coming-soon/"', count=5)

    # Pro tools stay open to the member, without the purple mark; a real subscriber keeps the mark and the manage link.
    def test_tools_open_and_mark_only_for_real_subscribers(self):
        self.assertTrue(can_use(self.member, "portfolio_pdf"))
        self.assertFalse(can_use(self.member, "pro_badge"))
        services.grant_manual(self.member, self.plan, timezone.now() + timedelta(days=3), "", None)
        page = self.client.get(reverse("billing:pricing"))
        self.assertContains(page, "Manage in Settings")
        self.assertNotContains(page, ">Get Pro</a>")
