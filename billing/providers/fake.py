"""A pretend provider for local work (BILLING_PROVIDER=fake, DEBUG only): the whole flow without keys.

The checkout and the portal are pages on this site (/billing/fake/...). Every change they make is sent as a SIGNED
webhook through the same pipeline as real providers (signature check, BillingEvent idempotency, lifecycle, emails), so
the developer exercises the real code. No network, no money, no card fields: the pages only have buttons.
"""
import hashlib
import hmac
import json
import time
import uuid
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .base import (CheckoutSession, InvalidSignature, Price, Provider, ProviderEvent, SubscriptionState, from_timestamp,
                   from_iso, user_id_from)

HEADER = "X-Fake-Signature"
TOLERANCE_SECONDS = 300
CHECKOUT_SALT = "billing.fake.checkout"


# Signing key for pretend webhooks (derived from SECRET_KEY, only for this site).
def _key():
    return hashlib.sha256(f"billing-fake-webhook:{settings.SECRET_KEY}".encode()).digest()


# Sign the body the same way real providers do (timestamp + HMAC).
def sign(body, stamp=None):
    stamp = int(stamp if stamp is not None else time.time())
    digest = hmac.new(_key(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={stamp},v1={digest}"


# The pretend provider.
class FakeProvider(Provider):
    name = "fake"

    # No keys are needed.
    def configured(self):
        return True

    # "Payment" is a page on this same site with buttons.
    def create_checkout(self, *, user, plan, period, customer_id, success_url, cancel_url):
        from billing.pricing import offer_token

        checkout_id = f"fake_chk_{uuid.uuid4().hex}"
        token = signing.dumps({"u": user.pk, "offer": offer_token(plan, self.name, period), "id": checkout_id},
                              salt=CHECKOUT_SALT)
        return CheckoutSession(checkout_id, reverse("billing:fake_checkout", args=[token]))

    # A local attempt is blocked by checking the OpenCheckout row on POST.
    def expire_checkout(self, checkout_id):
        return ""

    # The "portal" is a page on this same site.
    def create_portal(self, *, customer_id, subscription_id, return_url):
        return reverse("billing:fake_portal")

    # Check the X-Fake-Signature signature.
    def parse_webhook(self, body, headers):
        header = headers.get(HEADER) or ""
        parts = dict(piece.partition("=")[::2] for piece in header.split(",") if "=" in piece)
        try:
            stamp = int(parts.get("t", ""))
        except ValueError as error:
            raise InvalidSignature("bad timestamp") from error
        if abs(time.time() - stamp) > TOLERANCE_SECONDS:
            raise InvalidSignature("timestamp outside the tolerance")
        expected = sign(body, stamp).split("v1=", 1)[1]
        if not hmac.compare_digest(expected.encode(), parts.get("v1", "").encode()):
            raise InvalidSignature("signature mismatch")
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            raise InvalidSignature("invalid body") from error
        obj = data.get("data") or {}
        event = ProviderEvent(id=str(data.get("id") or ""), type=data.get("type", ""), kind=data.get("kind", "ignored"),
                              occurred_at=from_iso(data.get("created")))
        event.customer_id = obj.get("customer", "")
        event.subscription_id = obj.get("id", "")
        event.user_id = user_id_from(obj.get("user_id"))
        event.refund_full = bool(obj.get("refund_full"))
        if event.kind in ("subscription", "checkout") and obj.get("status"):
            event.subscription = state_from(obj)
        return [event]

    # A product is just a name.
    def ensure_product(self, plan):
        return f"fake_prod_{plan.code}"

    # A price with the amount inside the id itself, so it can be "read back".
    def create_price(self, *, plan, product_id, period, amount, currency):
        return Price(price_id=f"fake_price_{period}_{currency}_{amount}_{uuid.uuid4().hex[:6]}", amount=amount,
                     currency=currency, period=period)

    # Nothing needs archiving.
    def archive_price(self, price_id):
        return None

    # Read the amount from the price id.
    def read_price(self, price_id):
        try:
            _fake, _price, period, currency, amount, _suffix = price_id.split("_")
            return Price(price_id=price_id, amount=int(amount), currency=currency, period=period)
        except ValueError:
            return Price(price_id=price_id, amount=0, currency="", period="", active=False)

    # Cancellation: the "provider" sends a change webhook right away.
    def cancel(self, subscription_id, *, at_period_end):
        from billing.models import Subscription

        sub = Subscription.objects.filter(provider=self.name, external_id=subscription_id).first()
        if sub is None:
            return
        data = data_from(sub)
        if at_period_end:
            data["cancel_at_period_end"] = True
        else:
            data["status"] = "canceled"
        transaction.on_commit(lambda: deliver("subscription", "subscription.updated", data), robust=True)

    # State from the database (the pretend provider has no other source).
    def fetch_subscription(self, subscription_id):
        from billing.models import Subscription

        sub = Subscription.objects.filter(provider=self.name, external_id=subscription_id).first()
        return state_from(data_from(sub)) if sub else None


# Pretend subscription dictionary -> SubscriptionState.
def state_from(obj):
    return SubscriptionState(
        external_id=obj.get("id", ""), customer_id=obj.get("customer", ""), status=obj.get("status"),
        period=obj.get("period", ""), price_id=obj.get("price", ""), amount=obj.get("amount"),
        currency=obj.get("currency", ""), current_period_end=from_timestamp(obj.get("period_end")),
        cancel_at_period_end=bool(obj.get("cancel_at_period_end")), user_id=user_id_from(obj.get("user_id")),
    )


# Subscription from the database -> pretend provider dictionary.
def data_from(sub):
    end = sub.current_period_end or timezone.now()
    return {"id": sub.external_id, "customer": sub.customer_id, "status": sub.status, "period": sub.period,
            "price": sub.price_id, "amount": sub.amount, "currency": sub.currency,
            "period_end": int(end.timestamp()), "cancel_at_period_end": sub.cancel_at_period_end,
            "user_id": sub.user_id}


# A new pretend subscription after the "payment".
def new_subscription_data(user, plan, period, customer_id):
    days = 365 if period == "year" else 30
    end = timezone.now() + timedelta(days=days)
    return {"id": f"fake_sub_{uuid.uuid4().hex[:12]}", "customer": customer_id, "status": "active", "period": period,
            "price": plan.price_id("fake", period), "amount": plan.confirmed_for("fake")[period] if plan.confirmed_for("fake") else None,
            "currency": (plan.confirmed_for("fake") or {}).get("currency", plan.currency),
            "period_end": int(end.timestamp()), "cancel_at_period_end": False, "user_id": user.pk}


# Sign the event and pass it to the same webhook handler that real providers use.
def deliver(kind, event_type, data):
    from billing.webhooks import receive

    body = json.dumps({"id": f"fake_evt_{uuid.uuid4().hex}", "type": event_type, "kind": kind,
                       "created": timezone.now().isoformat(), "data": data}).encode()
    return receive("fake", body, {HEADER: sign(body)})
