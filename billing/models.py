"""Shipmark Pro models: plan, subscription, customer at the provider, webhook event log.

Card data never reaches this site: payment happens on the provider's own hosted page. Here we keep only what is
needed to know who has Pro until when, and to talk to the provider about it (its ids for the customer, the
subscription and the prices).
"""
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

# Provider subscriptions keep Pro this long after the paid period while the renewal webhook is on its way.
RENEWAL_LEEWAY = timedelta(days=2)


# A Pro plan: name, description of benefits, desired prices from the admin and prices confirmed by the provider.
class Plan(models.Model):
    """A plan as the admin edits it, plus what the provider confirmed.

    `monthly_amount` / `yearly_amount` are what the admin wants (minor units: cents). The amount that is charged is
    the provider's price, so Pricing shows only `confirmed[provider]` (written after a successful sync, never by hand):
    the page and the charge can never differ. A new amount creates a new provider price; existing subscribers keep the
    price they signed up with.
    """

    # Billing periods.
    class Period(models.TextChoices):
        MONTH = "month", _("Monthly")
        YEAR = "year", _("Yearly")

    code = models.SlugField(max_length=30, unique=True, help_text=_("A short internal name, e.g. pro. Not shown."))
    name = models.CharField(_("name"), max_length=60, default="Shipmark Pro")
    description = models.TextField(
        _("benefits"), blank=True,
        help_text=_("One benefit per line, shown on the Pricing page. Leave empty to show the standard list."),
    )
    currency = models.CharField(_("currency"), max_length=3, default="usd",
                                help_text=_("ISO code, e.g. usd or eur."))
    monthly_amount = models.PositiveIntegerField(_("monthly price"), help_text=_("In cents: 900 = 9.00."))
    yearly_amount = models.PositiveIntegerField(_("yearly price"), help_text=_("In cents: 9000 = 90.00."))
    # {"stripe": {"month": "price_...", "year": "price_..."}, "paddle": {...}}: the prices new checkouts use.
    provider_price_ids = models.JSONField(_("provider price ids"), default=dict, blank=True)
    # {"stripe": "prod_...", "paddle": "pro_..."}: the product the prices belong to (created on the first sync).
    provider_product_ids = models.JSONField(default=dict, blank=True)
    # {"stripe": {"currency": "usd", "month": 900, "year": 9000, "at": "2026-11-21T..."}}: read back from the provider.
    confirmed = models.JSONField(default=dict, blank=True, editable=False)
    sync_error = models.CharField(max_length=200, blank=True, editable=False)
    is_active = models.BooleanField(_("active"), default=True,
                                    help_text=_("Inactive plans are not offered. Existing subscribers keep them."))
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Ordering and names in the admin.
    class Meta:
        ordering = ("order", "pk")
        verbose_name = _("plan")
        verbose_name_plural = _("plans")

    # Plan name.
    def __str__(self):
        return self.name

    # Prices the provider confirmed: {"currency", "month", "year"} or None.
    def confirmed_for(self, provider):
        data = (self.confirmed or {}).get(provider) or {}
        ids = (self.provider_price_ids or {}).get(provider) or {}
        if (not all(type(data.get(p)) is int and data[p] > 0 for p in ("month", "year"))
                or not ids.get("month") or not ids.get("year") or not data.get("currency")):
            return None
        return {"currency": data.get("currency", self.currency), "month": data["month"], "year": data["year"]}

    # The provider's price ID for a period ("" if not synced yet).
    def price_id(self, provider, period):
        return ((self.provider_price_ids or {}).get(provider) or {}).get(period, "")


# A person's subscription: from the provider (webhooks) or granted by hand in the admin.
class Subscription(models.Model):
    """One provider subscription or a manual grant, with a history of the member's access.

    Only webhooks (after the signature check) and `billing_maintenance` change a provider subscription; a manual one is
    granted and revoked in the admin. `last_event_at` is the time of the newest provider event applied, so an older
    event that arrives late never overwrites a newer state.
    """

    # Subscription state (internal names that both providers' statuses map to).
    class Status(models.TextChoices):
        TRIALING = "trialing", _("Trial")
        ACTIVE = "active", _("Active")
        PAST_DUE = "past_due", _("Payment failed")
        CANCELED = "canceled", _("Canceled")
        EXPIRED = "expired", _("Ended")

    # Where the subscription comes from.
    class Source(models.TextChoices):
        PROVIDER = "provider", _("Payment provider")
        MANUAL = "manual", _("Granted by the team")

    LIVE_STATUSES = (Status.TRIALING, Status.ACTIVE, Status.PAST_DUE)

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions")
    plan = models.ForeignKey(Plan, on_delete=models.SET_NULL, null=True, blank=True, related_name="subscriptions")
    period = models.CharField(max_length=5, choices=Plan.Period.choices, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.PROVIDER)
    provider = models.CharField(max_length=10, blank=True)
    external_id = models.CharField(max_length=80, blank=True)
    customer_id = models.CharField(max_length=80, blank=True)
    price_id = models.CharField(max_length=80, blank=True)
    amount = models.PositiveIntegerField(null=True, blank=True)  # what this subscriber pays, minor units
    currency = models.CharField(max_length=3, blank=True)
    current_period_end = models.DateTimeField(_("paid until"), null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    grace_until = models.DateTimeField(null=True, blank=True)
    note = models.CharField(_("note"), max_length=200, blank=True)
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    last_event_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Constraints: one external id per provider; an index for finding a person's live subscriptions.
    class Meta:
        ordering = ("-started_at", "-pk")
        constraints = [
            models.UniqueConstraint(fields=["provider", "external_id"], condition=~Q(external_id=""),
                                    name="one_row_per_provider_subscription"),
        ]
        indexes = [models.Index(fields=["user", "status"])]
        verbose_name = _("subscription")
        verbose_name_plural = _("subscriptions")

    # Label in logs and the admin.
    def __str__(self):
        return f"{self.user} · {self.get_status_display()}"

    # Whether the subscription has not ended yet (it may become active again).
    @property
    def is_live(self):
        return self.status in self.LIVE_STATUSES

    # Whether the subscription gives Pro right now.
    def grants_pro(self, now=None):
        """Pro now? Trial and active until the paid date (+2 days for the provider's renewal webhook; manual: exactly
        until its date); a failed payment keeps Pro until the grace date."""
        now = now or timezone.now()
        if self.status in (self.Status.TRIALING, self.Status.ACTIVE):
            if self.current_period_end is None:
                return False
            renewing = self.source == self.Source.PROVIDER and not self.cancel_at_period_end
            leeway = RENEWAL_LEEWAY if renewing else timedelta(0)
            return now < self.current_period_end + leeway
        if self.status == self.Status.PAST_DUE:
            return self.grace_until is not None and now < self.grace_until
        return False


# Query condition: subscriptions that give Pro at `now` (the same rule as grants_pro).
def granting_q(now, prefix=""):
    """The rule of Subscription.grants_pro as a query filter (lists and the admin use it, one query for many people)."""
    S = Subscription
    p = prefix
    running = Q(**{f"{p}status__in": (S.Status.TRIALING, S.Status.ACTIVE)})
    provider_ok = (Q(**{f"{p}source": S.Source.PROVIDER})
                   & (Q(**{f"{p}current_period_end__gt": now})
                      | Q(**{f"{p}cancel_at_period_end": False, f"{p}current_period_end__gt": now - RENEWAL_LEEWAY})))
    manual_ok = Q(**{f"{p}source": S.Source.MANUAL, f"{p}current_period_end__gt": now})
    grace = Q(**{f"{p}status": S.Status.PAST_DUE, f"{p}grace_until__gt": now})
    return (running & (provider_ok | manual_ok)) | grace


# The person's customer at the provider (to open the portal and avoid duplicates).
class BillingCustomer(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="billing_customers")
    provider = models.CharField(max_length=10)
    external_id = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

    # One provider customer is one person.
    class Meta:
        ordering = ("-created_at", "-pk")
        constraints = [models.UniqueConstraint(fields=["provider", "external_id"], name="one_user_per_provider_customer")]
        verbose_name = _("billing customer")
        verbose_name_plural = _("billing customers")

    # Label for the admin.
    def __str__(self):
        return f"{self.user} · {self.provider}"


# One unfinished payment attempt per user, so two tabs cannot create two subscriptions.
class OpenCheckout(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="open_checkout")
    provider = models.CharField(max_length=10)
    external_id = models.CharField(max_length=100)
    price_id = models.CharField(max_length=80)
    url = models.URLField(max_length=2000)
    expires_at = models.DateTimeField()


# Webhook event log: idempotency (unique event id) and debugging. No payment data.
class BillingEvent(models.Model):
    """One provider event. The unique (provider, event_id) pair makes a repeated delivery a no-op.

    Only the id, type, times, outcome and a short error class are stored: never the payload, card details or emails."""

    # Processing result.
    class Status(models.TextChoices):
        RECEIVED = "received", _("Received")
        PROCESSED = "processed", _("Processed")
        IGNORED = "ignored", _("Ignored (not used)")
        STALE = "stale", _("Older than the saved state")
        FAILED = "failed", _("Failed")

    DONE = (Status.PROCESSED, Status.IGNORED, Status.STALE)

    provider = models.CharField(max_length=10)
    event_id = models.CharField(max_length=100)
    event_type = models.CharField(max_length=60)
    occurred_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(auto_now_add=True, db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RECEIVED)
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.CharField(max_length=200, blank=True)
    subscription = models.ForeignKey(Subscription, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="events")

    # Unique pair (provider, event id).
    class Meta:
        ordering = ("-received_at", "-pk")
        constraints = [models.UniqueConstraint(fields=["provider", "event_id"], name="one_row_per_provider_event")]
        verbose_name = _("billing event")
        verbose_name_plural = _("billing events")

    # Label for the admin.
    def __str__(self):
        return f"{self.provider} {self.event_type} {self.event_id}"
