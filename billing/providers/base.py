"""Shared payment provider interface and normalised data (events, subscription state, price).

Every provider (Stripe, Paddle, the local fake) turns its own objects into these few dataclasses, so the rest of the
app (webhook processing, the lifecycle, the admin price sync) never sees a provider's field names.
Providers talk only to their own FIXED API hosts (internal project notes section 6): no address here comes from a user.
"""
from dataclasses import dataclass
from datetime import datetime, timezone as dt_timezone


# The webhook signature failed the check (missing, or the timestamp is old).
class InvalidSignature(Exception):
    pass


# The provider returned an error or is unavailable; the message has no secrets or payment data.
class ProviderError(Exception):
    pass


# Subscription state as the provider sees it, in internal names.
@dataclass
class SubscriptionState:
    external_id: str
    customer_id: str = ""
    status: str | None = None  # Subscription.Status value; None = not a state we keep (e.g. Stripe "incomplete")
    period: str = ""
    price_id: str = ""
    amount: int | None = None
    currency: str = ""
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False
    user_id: int | None = None


# One webhook event in internal form.
@dataclass
class ProviderEvent:
    id: str
    type: str  # the provider's own name, kept for the log
    kind: str  # checkout | subscription | payment_failed | refund | ignored
    occurred_at: datetime
    subscription: SubscriptionState | None = None
    subscription_id: str = ""
    customer_id: str = ""
    user_id: int | None = None
    refund_full: bool = False
    invoice_id: str = ""
    payment_intent_id: str = ""


# A price at the provider: id, amount in smallest units, currency, period, whether active.
@dataclass
class Price:
    price_id: str
    amount: int
    currency: str
    period: str
    active: bool = True


# An unfinished payment at the provider that can be reopened or closed.
@dataclass(frozen=True)
class CheckoutSession:
    id: str
    url: str


# Base provider class: what every adapter must be able to do.
class Provider:
    name = ""

    # Whether the keys the provider needs are set.
    def configured(self):
        raise NotImplementedError

    # Create a payment session on the provider's page.
    def create_checkout(self, *, user, plan, period, customer_id, success_url, cancel_url):
        raise NotImplementedError

    # Close an old payment attempt, or return the subscription id if the payment already went through.
    def expire_checkout(self, checkout_id):
        raise NotImplementedError

    # Create a link to the subscription management portal (card, invoices, cancellation).
    def create_portal(self, *, customer_id, subscription_id, return_url):
        raise NotImplementedError

    # Check the signature and parse the webhook body into events; without a signature, InvalidSignature.
    def parse_webhook(self, body, headers):
        raise NotImplementedError

    # Create the plan's product at the provider if it does not exist yet; return its id.
    def ensure_product(self, plan):
        raise NotImplementedError

    # Create a new price for a period.
    def create_price(self, *, plan, product_id, period, amount, currency):
        raise NotImplementedError

    # Archive an old price (new payments do not see it, current subscriptions stay on it).
    def archive_price(self, price_id):
        raise NotImplementedError

    # Read a price from the provider.
    def read_price(self, price_id):
        raise NotImplementedError

    # Cancel a subscription: at the end of the period or right away.
    def cancel(self, subscription_id, *, at_period_end):
        raise NotImplementedError

    # Read the current subscription state (for the daily reconciliation).
    def fetch_subscription(self, subscription_id):
        raise NotImplementedError

    # Find the subscription by the exact invoice or payment, for a refund.
    def refund_subscription_id(self, event):
        return event.subscription_id


# Turn Unix seconds into a UTC datetime.
def from_timestamp(value):
    if value in (None, ""):
        return None
    return datetime.fromtimestamp(int(value), tz=dt_timezone.utc)


# Parse an ISO 8601 date (Paddle) into a timezone-aware datetime.
def from_iso(value):
    if not value:
        return None
    text = str(value).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt_timezone.utc)


# The user's number from the provider metadata (None if missing or not a number).
def user_id_from(value):
    try:
        number = int(str(value))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None
