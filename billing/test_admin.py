"""Billing admin tests: plans (add, change, 9.99 prices), subscriptions, event log and how prices reach Pricing."""
import re
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from moderation.models import AuditLog
from projects.tests import make_user

from . import pricing, services
from .admin import PlanForm
from .models import BillingEvent, Plan, Subscription
from .providers import fake
from .providers.base import ProviderError

PLAN_DATA = {"code": "pro", "name": "Shipmark Pro", "description": "", "currency": "usd",
             "monthly_amount": "9.99", "yearly_amount": "99.90", "is_active": "on", "order": "0"}


# A field value from the admin form HTML (what a person sees in the field).
def input_value(response, name):
    match = re.search(rf'<input[^>]*name="{name}"[^>]*>', response.content.decode())
    value = re.search(r'value="([^"]*)"', match.group(0)) if match else None
    return value.group(1) if value else None


# Price parsing in the plan form: dot and comma, Decimal precision, limits, currencies without cents, unknown currency.
class PlanPriceFormTests(TestCase):
    # Check one price through the new plan form; return the form.
    def form(self, monthly, currency="usd", yearly="99.90", instance=None, **extra):
        data = {**PLAN_DATA, "currency": currency, "monthly_amount": monthly, "yearly_amount": yearly, **extra}
        return PlanForm(data, instance=instance)

    # Normal prices become exact smallest units without float errors.
    def test_decimal_prices_become_exact_minor_units(self):
        for text, minor in (("9.99", 999), ("9,99", 999), ("19.90", 1990), ("19,9", 1990), ("0.10", 10),
                            ("0,01", 1), (" 12 ", 1200), ("9.990", 999), ("999999.99", 99999999)):
            with self.subTest(text=text):
                form = self.form(text)
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data["monthly_amount"], minor)
                self.assertIs(type(form.cleaned_data["monthly_amount"]), int)
        self.assertEqual(self.form("9.99").save().monthly_amount, 999)

    # Wrong, zero, negative and too precise prices get a clear error.
    def test_bad_prices_are_refused_with_a_reason(self):
        cases = {"9.999": "at most 2 digits", "-1": "greater than zero", "0": "greater than zero",
                 "0.00": "greater than zero", "abc": "like 9.99", "1,000.00": "like 9.99", "1e3": "like 9.99",
                 "9.": "like 9.99", "": "required", "1000000": "Too large"}
        for text, message in cases.items():
            with self.subTest(text=text):
                form = self.form(text)
                self.assertFalse(form.is_valid())
                self.assertIn(message, " ".join(form.errors["monthly_amount"]))

    # A currency without cents is multiplied by 1; a fraction is an error for it.
    def test_zero_decimal_and_three_decimal_currencies(self):
        form = self.form("1500", currency="JPY", yearly="15000")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual((form.cleaned_data["monthly_amount"], form.cleaned_data["currency"]), (1500, "jpy"))
        self.assertIn("whole number", " ".join(self.form("15.5", currency="jpy", yearly="150").errors["monthly_amount"]))
        kwd = self.form("1.23", currency="kwd", yearly="12.30")
        self.assertTrue(kwd.is_valid(), kwd.errors)
        self.assertEqual(kwd.cleaned_data["monthly_amount"], 1230)  # last digit 0, as the providers require
        self.assertIn("monthly_amount", self.form("1.234", currency="kwd", yearly="12.30").errors)

    # An unknown currency stops saving with an explanation instead of silently counting cents.
    def test_unknown_currency_is_refused(self):
        for code in ("xyz", "huf"):
            with self.subTest(code=code):
                form = self.form("9.99", currency=code)
                self.assertFalse(form.is_valid())
                self.assertIn("cannot be converted safely", " ".join(form.errors["currency"]))
                self.assertIn("Fix the currency first", " ".join(form.errors["monthly_amount"]))
        self.assertIn("three-letter", " ".join(self.form("9.99", currency="us").errors["currency"]))

    # An existing plan shows 9.99, and saving the same data again does not change the cents.
    def test_existing_plan_shows_plain_price_and_resaving_is_stable(self):
        plan = Plan.objects.create(code="pro", monthly_amount=999, yearly_amount=9990)
        form = PlanForm(instance=plan)
        self.assertEqual((form["monthly_amount"].value(), form["yearly_amount"].value()), ("9.99", "99.90"))
        for _ in range(2):
            data = {**PLAN_DATA, "monthly_amount": form["monthly_amount"].value(),
                    "yearly_amount": form["yearly_amount"].value()}
            form = PlanForm(data, instance=plan)
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual(form.changed_data, [])
            plan = form.save()
            plan.refresh_from_db()
            self.assertEqual((plan.monthly_amount, plan.yearly_amount), (999, 9990))
            form = PlanForm(instance=plan)
        self.assertEqual(PlanForm({**PLAN_DATA, "monthly_amount": "9,990"}, instance=plan).changed_data, [])
        jpy = Plan.objects.create(code="jp", currency="jpy", monthly_amount=1500, yearly_amount=15000)
        self.assertEqual(PlanForm(instance=jpy)["monthly_amount"].value(), "1500")

    # A sharp price change needs confirmation only for an existing plan.
    def test_big_change_is_confirmed_only_when_editing(self):
        self.assertTrue(self.form("999.99", yearly="9999.99").is_valid())
        plan = Plan.objects.create(code="pro", monthly_amount=999, yearly_amount=9990)
        saved = lambda: Plan.objects.get(pk=plan.pk)  # noqa: E731 - validation fills the instance it is given
        self.assertIn("confirm_big_change", self.form("99.99", instance=saved()).errors)
        self.assertIn("confirm_big_change", self.form("9.99", yearly="9.99", instance=saved()).errors)
        self.assertTrue(self.form("99.99", instance=saved(), confirm_big_change="on").is_valid())
        self.assertTrue(self.form("19.99", instance=saved()).is_valid())

    # Price error messages are translated into Ukrainian.
    def test_messages_are_translated(self):
        with translation.override("uk"):
            errors = " ".join(self.form("-1").errors["monthly_amount"] + self.form("9.999").errors["monthly_amount"])
        self.assertNotIn("greater than zero", errors)
        self.assertNotIn("digits after", errors)
        self.assertRegex(errors, "[а-яіїє]")

    # Conversions in both directions agree for every known currency.
    def test_round_trip_for_every_known_currency(self):
        for code in sorted(pricing.TWO_DECIMAL | pricing.ZERO_DECIMAL | pricing.THREE_DECIMAL):
            with self.subTest(code=code):
                minor = 1500 if code in pricing.ZERO_DECIMAL else 1990
                text = pricing.plain_amount(minor, code)
                self.assertEqual(pricing.to_minor(PlanForm.base_fields["monthly_amount"].parse(text), code), minor)


# Plan admin through the test client: add, change, actions, the hint and what Pricing shows.
@override_settings(DEBUG=True, BILLING_ENABLED=True, BILLING_PROVIDER="fake", BILLING_CHECKOUT_OPEN=True)
class PlanAdminTests(TestCase):
    # Superuser sign-in.
    def setUp(self):
        self.admin = make_user("plan-admin", is_superuser=True, is_staff=True, email="boss@example.com")
        self.client.force_login(self.admin)

    # Add a plan through the admin form.
    def add_plan(self, **data):
        return self.client.post(reverse("admin:billing_plan_add"), {**PLAN_DATA, **data})

    # Reproduces the bug: creating a plan crashed with AttributeError in save_model.
    def test_add_view_creates_plan_and_pricing_offers_it(self):
        page = self.client.get(reverse("admin:billing_plan_add"))
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'name="confirm_big_change"')
        self.assertContains(page, "nothing to copy")
        response = self.add_plan()
        self.assertEqual(response.status_code, 302)
        plan = Plan.objects.get()
        self.assertEqual((plan.monthly_amount, plan.yearly_amount, plan.currency), (999, 9990, "usd"))
        self.assertEqual(plan.confirmed_for("fake"), {"currency": "usd", "month": 999, "year": 9990})
        created = AuditLog.objects.get(action="billing.plan.created")
        self.assertEqual(created.metadata["changes"]["monthly_amount"], {"old": None, "new": "9.99 USD"})
        self.assertEqual(created.metadata["changes"]["yearly_amount"]["new"], "99.90 USD")
        synced = AuditLog.objects.get(action="billing.plan.price_changed")
        self.assertIn({"period": "month", "old": None, "new": 999, "old_price": None, "new_price": "9.99"},
                      synced.metadata["changes"])
        changelist = self.client.get(reverse("admin:billing_plan_changelist")).content.decode()
        self.assertIn("$9.99 / mo", changelist)
        self.assertIn("$99.90 / yr", changelist)

        # The page price, the signed offer, the provider price and the subscription amount are one number.
        buyer = make_user("buyer", email="buyer@example.com")
        self.client.force_login(buyer)
        page = self.client.get(reverse("billing:pricing"), {"period": "month"})
        self.assertContains(page, "Get Pro monthly")
        self.assertContains(page, "$9.99")
        self.assertContains(self.client.get(reverse("billing:pricing")), "$99.90")
        checkout = self.client.post(reverse("billing:checkout"), {"offer": page.context["offer"]["token"]})
        self.assertEqual(checkout.status_code, 303)
        self.assertContains(self.client.get(checkout["Location"]), "$9.99")
        price_id = plan.price_id("fake", "month")
        self.assertEqual(fake.FakeProvider().read_price(price_id).amount, 999)
        self.client.post(checkout["Location"], {"action": "pay"})
        sub = Subscription.objects.get(user=buyer)
        self.assertEqual((sub.amount, sub.price_id, sub.period), (999, price_id, "month"))

    # Change: the form shows 9.99; saving again changes nothing; a sharp change needs confirmation and is logged.
    def test_change_view_saves_and_logs_plain_prices(self):
        self.add_plan()
        plan = Plan.objects.get()
        url = reverse("admin:billing_plan_change", args=[plan.pk])
        page = self.client.get(url)
        self.assertEqual((input_value(page, "monthly_amount"), input_value(page, "yearly_amount")), ("9.99", "99.90"))
        self.assertContains(page, 'name="confirm_big_change"')
        ids = Plan.objects.get().provider_price_ids
        for _ in range(2):
            same = {**PLAN_DATA, "monthly_amount": input_value(page, "monthly_amount"),
                    "yearly_amount": input_value(page, "yearly_amount")}
            self.assertEqual(self.client.post(url, same).status_code, 302)
            page = self.client.get(url)
        plan.refresh_from_db()
        self.assertEqual((plan.monthly_amount, plan.yearly_amount, plan.provider_price_ids), (999, 9990, ids))
        self.assertFalse(AuditLog.objects.filter(action="billing.plan.changed").exists())

        refused = self.client.post(url, {**PLAN_DATA, "monthly_amount": "99,99"})
        self.assertEqual(refused.status_code, 200)
        self.assertContains(refused, "more than 3 times")
        self.assertEqual(Plan.objects.get().monthly_amount, 999)
        self.assertEqual(self.client.post(url, {**PLAN_DATA, "monthly_amount": "99,99",
                                                "confirm_big_change": "on"}).status_code, 302)
        plan.refresh_from_db()
        self.assertEqual((plan.monthly_amount, plan.confirmed_for("fake")["month"]), (9999, 9999))
        log = AuditLog.objects.get(action="billing.plan.changed")
        self.assertEqual(log.metadata["changes"], {"monthly_amount": {"old": "9.99 USD", "new": "99.99 USD"}})
        self.assertTrue(log.metadata["big_change_confirmed"])
        self.assertEqual(input_value(self.client.get(url), "monthly_amount"), "99.99")

    # List actions: create prices again and reconcile with the provider.
    def test_plan_actions(self):
        self.add_plan()
        plan = Plan.objects.get()
        changelist = reverse("admin:billing_plan_changelist")
        Plan.objects.filter(pk=plan.pk).update(confirmed={}, provider_price_ids={})
        response = self.client.post(changelist, {"action": "push_prices", "_selected_action": [plan.pk]}, follow=True)
        self.assertContains(response, "New prices created at the provider")
        self.assertEqual(Plan.objects.get().confirmed_for("fake")["month"], 999)
        response = self.client.post(changelist, {"action": "sync_from_provider", "_selected_action": [plan.pk]},
                                    follow=True)
        self.assertContains(response, "exactly the prices set here")

    # A provider refusal while adding keeps the plan and shows the reason instead of crashing.
    def test_provider_error_on_add_is_shown(self):
        with patch.object(fake.FakeProvider, "create_price", side_effect=ProviderError("declined")):
            response = self.client.post(reverse("admin:billing_plan_add"), PLAN_DATA, follow=True)
        self.assertContains(response, "did not accept the new prices")
        plan = Plan.objects.get()
        self.assertEqual(plan.sync_error, "declined")
        self.assertIsNone(plan.confirmed_for("fake"))

    # Subscriptions: list, manual grant (add GET/POST), view without change, revoke action.
    def test_subscription_admin_pages_and_revoke(self):
        member = make_user("member")
        add = reverse("admin:billing_subscription_add")
        self.assertEqual(self.client.get(add).status_code, 200)
        response = self.client.post(add, {"user": member.pk, "note": "gift", "current_period_end_0": "2099-01-01",
                                          "current_period_end_1": "12:00:00"})
        self.assertEqual(response.status_code, 302)
        sub = Subscription.objects.get(user=member)
        changelist = reverse("admin:billing_subscription_changelist")
        for query in ("", "?live=yes", "?live=no", "?source__exact=manual"):
            self.assertEqual(self.client.get(changelist + query).status_code, 200)
        change = reverse("admin:billing_subscription_change", args=[sub.pk])
        self.assertContains(self.client.get(change), "gift")
        self.assertEqual(self.client.post(change, {"note": "edited"}).status_code, 403)
        response = self.client.post(changelist, {"action": "revoke_manual", "_selected_action": [sub.pk]}, follow=True)
        self.assertContains(response, "Revoked: 1.")
        self.assertFalse(Subscription.objects.get(pk=sub.pk).grants_pro())

    # Event log: list, view, no adding or changing, webhook health page.
    def test_billing_event_admin_pages(self):
        event = BillingEvent.objects.create(provider="fake", event_id="evt_1", event_type="subscription",
                                            status=BillingEvent.Status.FAILED, error="IntegrityError")
        self.assertContains(self.client.get(reverse("admin:billing_billingevent_changelist")), "IntegrityError")
        self.assertEqual(self.client.get(reverse("admin:billing_billingevent_add")).status_code, 403)
        change = reverse("admin:billing_billingevent_change", args=[event.pk])
        self.assertContains(self.client.get(change), "evt_1")
        self.assertEqual(self.client.post(change, {"status": "processed"}).status_code, 403)
        self.assertContains(self.client.get(reverse("admin:billing_billingevent_webhook_health")), "Webhook health")
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

    # With Billing off the section is closed (403) instead of crashing; the plan hint says so.
    def test_billing_off_closes_the_section(self):
        plan = Plan.objects.create(code="pro", monthly_amount=999, yearly_amount=9990)
        sub = services.grant_manual(self.admin, plan, timezone.now() + timedelta(days=3), "", None)
        with override_settings(BILLING_ENABLED=False):
            for url in (reverse("admin:billing_plan_changelist"), reverse("admin:billing_plan_add"),
                        reverse("admin:billing_plan_change", args=[plan.pk]),
                        reverse("admin:billing_subscription_changelist"),
                        reverse("admin:billing_subscription_change", args=[sub.pk]),
                        reverse("admin:billing_billingevent_changelist")):
                with self.subTest(url=url):
                    self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
