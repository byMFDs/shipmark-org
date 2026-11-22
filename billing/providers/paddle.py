"""Paddle Billing adapter: a separate httpx client for the fixed Paddle API only (not safe_fetch: it is not a user's address).

Hosts: https://api.paddle.com (production) or https://sandbox-api.paddle.com (PADDLE_ENVIRONMENT=sandbox). Bearer API
key from env. Checkout passes an API-created transaction to a Paddle-hosted link. Webhooks verify the
"Paddle-Signature: ts=...;h1=..." header (HMAC-SHA256 of "ts:body" with the endpoint's secret),
checked before anything else, with a 5-minute window against replays.
"""
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode, urlsplit

import httpx
from django.conf import settings

from .base import (CheckoutSession, InvalidSignature, Price, Provider, ProviderError, ProviderEvent, SubscriptionState, from_iso,
                   user_id_from)

HOSTS = {"production": "https://api.paddle.com", "sandbox": "https://sandbox-api.paddle.com"}
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
TOLERANCE_SECONDS = 300
STATUS = {"active": "active", "trialing": "trialing", "past_due": "past_due", "paused": "expired", "canceled": "canceled"}
SUBSCRIPTION_EVENTS = {"subscription.created", "subscription.activated", "subscription.updated", "subscription.canceled",
                       "subscription.past_due", "subscription.paused", "subscription.resumed", "subscription.trialing"}


# The Paddle Billing adapter.
class PaddleProvider(Provider):
    name = "paddle"

    # API address by environment (only two fixed hosts).
    def __init__(self):
        self.base = HOSTS.get(settings.PADDLE_ENVIRONMENT)

    # Whether the API key and the webhook secret are set.
    def configured(self):
        return bool(self.base and settings.PADDLE_API_KEY and settings.PADDLE_WEBHOOK_SECRET and _hosted_checkout_url())

    # One request to the Paddle API; an error becomes ProviderError without the response body (it may hold customer data).
    def _request(self, method, path, payload=None):
        if not self.base or not settings.PADDLE_API_KEY:
            raise ProviderError("Paddle API credentials or environment are missing")
        headers = {"Authorization": f"Bearer {settings.PADDLE_API_KEY}", "Content-Type": "application/json",
                   "Paddle-Version": "1"}
        try:
            with httpx.Client(base_url=self.base, timeout=TIMEOUT, follow_redirects=False) as client:
                response = client.request(method, path, headers=headers, json=payload)
        except httpx.HTTPError as error:
            raise ProviderError(f"Paddle: {type(error).__name__}") from error
        if not response.is_success:
            raise ProviderError(f"Paddle: HTTP {response.status_code}")
        try:
            return response.json().get("data") or {}
        except ValueError as error:
            raise ProviderError("Paddle: invalid JSON") from error

    # A transaction with the plan price; the person pays on Paddle's payment page.
    def create_checkout(self, *, user, plan, period, customer_id, success_url, cancel_url):
        url = _hosted_checkout_url()
        if not url:
            raise ProviderError("PADDLE_CHECKOUT_URL must be a Paddle-hosted checkout link")
        currency = plan.confirmed_for(self.name)["currency"].upper()
        conversions = self._request("GET", "/settings/currency-conversions")
        features = self._request("GET", "/settings/checkout-features")
        if (not conversions or any(code != currency and value.get("enabled") for code, value in conversions.items())
                or features.get("discounts_enabled") is not False):
            raise ProviderError("Paddle price localization and checkout discounts must be disabled")
        payload = {
            "items": [{"price_id": plan.price_id(self.name, period), "quantity": 1}],
            "custom_data": {"user_id": str(user.pk)},
            "currency_code": currency,
        }
        if customer_id:
            payload["customer_id"] = customer_id
        data = self._request("POST", "/transactions", payload)
        totals = (data.get("details") or {}).get("totals") or {}
        amount = plan.confirmed_for(self.name)[period]
        if not data.get("id") or data.get("currency_code") != currency or str(totals.get("total")) != str(amount):
            raise ProviderError("Paddle: transaction total differs from the listed price")
        return CheckoutSession(data["id"], f"{url}?{urlencode({'transaction_id': data['id']})}")

    # Cancel an unpaid transaction, or return the subscription Paddle created.
    def expire_checkout(self, checkout_id):
        path = f"/transactions/{checkout_id}"
        data = self._request("GET", path)
        if data.get("status") in ("draft", "ready"):
            try:
                data = self._request("PATCH", path, {"status": "canceled"})
            except ProviderError:
                data = self._request("GET", path)
        if data.get("status") == "canceled":
            return ""
        if data.get("subscription_id"):
            return data["subscription_id"]
        raise ProviderError("Paddle: checkout has not settled yet")

    # Paddle customer portal session.
    def create_portal(self, *, customer_id, subscription_id, return_url):
        payload = {"subscription_ids": [subscription_id]} if subscription_id else {}
        data = self._request("POST", f"/customers/{customer_id}/portal-sessions", payload)
        urls = data.get("urls") or {}
        return (urls.get("general") or {}).get("overview") or ""

    # Check Paddle-Signature (ts + h1) and return one event.
    def parse_webhook(self, body, headers):
        secret = settings.PADDLE_WEBHOOK_SECRET
        header = headers.get("Paddle-Signature") or ""
        if not header or not secret:
            raise InvalidSignature("missing signature or secret")
        parts = {}
        signatures = []
        for piece in header.split(";"):
            key, _sep, value = piece.partition("=")
            if key == "h1":
                signatures.append(value)
            else:
                parts[key] = value
        try:
            stamp = int(parts.get("ts", ""))
        except ValueError as error:
            raise InvalidSignature("bad timestamp") from error
        if abs(time.time() - stamp) > TOLERANCE_SECONDS:
            raise InvalidSignature("timestamp outside the tolerance")
        expected = hmac.new(secret.encode(), f"{stamp}:".encode() + body, hashlib.sha256).hexdigest()
        if not any(hmac.compare_digest(expected.encode(), s.encode()) for s in signatures):
            raise InvalidSignature("signature mismatch")
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            raise InvalidSignature("invalid body") from error
        return [self._event(data)]

    # Turn a Paddle event into a ProviderEvent.
    def _event(self, data):
        kind_of = data.get("event_type", "")
        obj = data.get("data") or {}
        event = ProviderEvent(id=str(data.get("event_id") or ""), type=kind_of, kind="ignored",
                              occurred_at=from_iso(data.get("occurred_at")))
        if kind_of in SUBSCRIPTION_EVENTS:
            event.kind = "subscription"
            event.subscription = subscription_state(obj)
        elif kind_of == "transaction.completed" and obj.get("subscription_id"):
            event.kind = "checkout"
            event.customer_id = obj.get("customer_id") or ""
            event.subscription_id = obj.get("subscription_id") or ""
            event.user_id = user_id_from((obj.get("custom_data") or {}).get("user_id"))
        elif kind_of == "transaction.payment_failed":
            event.kind = "payment_failed"
            event.customer_id = obj.get("customer_id") or ""
            event.subscription_id = obj.get("subscription_id") or ""
        elif kind_of in ("adjustment.created", "adjustment.updated") and obj.get("action") == "refund":
            if obj.get("status") == "approved":
                event.kind = "refund"
                event.customer_id = obj.get("customer_id") or ""
                event.subscription_id = obj.get("subscription_id") or ""
                event.invoice_id = obj.get("transaction_id") or ""
                event.refund_full = obj.get("type") == "full"
        return event

    # Look up the subscription through the transaction when its id is missing from the return.
    def refund_subscription_id(self, event):
        if event.subscription_id or not event.invoice_id:
            return event.subscription_id
        data = self._request("GET", f"/transactions/{event.invoice_id}")
        return data.get("subscription_id") or ""

    # The plan's product in Paddle.
    def ensure_product(self, plan):
        product = (plan.provider_product_ids or {}).get(self.name)
        if product:
            return product
        data = self._request("POST", "/products", {"name": plan.name, "tax_category": "standard",
                                                   "custom_data": {"plan": plan.code}})
        return data["id"]

    # A new price with a monthly or yearly billing cycle.
    def create_price(self, *, plan, product_id, period, amount, currency):
        data = self._request("POST", "/prices", {
            "product_id": product_id,
            "description": f"{plan.name} ({period})",
            "unit_price": {"amount": str(amount), "currency_code": currency.upper()},
            "billing_cycle": {"interval": period, "frequency": 1},
            "tax_mode": "internal",
            "quantity": {"minimum": 1, "maximum": 1},
            "custom_data": {"plan": plan.code, "period": period},
        })
        return _price(data)

    # Archive the old price.
    def archive_price(self, price_id):
        self._request("PATCH", f"/prices/{price_id}", {"status": "archived"})

    # Read a price.
    def read_price(self, price_id):
        return _price(self._request("GET", f"/prices/{price_id}"))

    # Cancel at the end of the period or right away.
    def cancel(self, subscription_id, *, at_period_end):
        self._request("POST", f"/subscriptions/{subscription_id}/cancel",
                      {"effective_from": "next_billing_period" if at_period_end else "immediately"})

    # Current subscription state.
    def fetch_subscription(self, subscription_id):
        return subscription_state(self._request("GET", f"/subscriptions/{subscription_id}"))


# Paddle subscription -> SubscriptionState.
def subscription_state(obj):
    items = obj.get("items") or [{}]
    price = (items[0] or {}).get("price") or {}
    unit = price.get("unit_price") or {}
    scheduled = obj.get("scheduled_change") or {}
    cancelling = scheduled.get("action") == "cancel"
    period_end = (obj.get("current_billing_period") or {}).get("ends_at")
    if cancelling and scheduled.get("effective_at"):
        period_end = scheduled["effective_at"]
    try:
        amount = int(unit.get("amount")) if unit.get("amount") is not None else None
    except (TypeError, ValueError):
        amount = None
    return SubscriptionState(
        external_id=str(obj.get("id", "")),
        customer_id=str(obj.get("customer_id") or ""),
        status=STATUS.get(obj.get("status")),
        period=(price.get("billing_cycle") or obj.get("billing_cycle") or {}).get("interval", ""),
        price_id=str(price.get("id") or ""),
        amount=amount,
        currency=str(unit.get("currency_code") or obj.get("currency_code") or "").lower(),
        current_period_end=from_iso(period_end),
        cancel_at_period_end=cancelling,
        user_id=user_id_from((obj.get("custom_data") or {}).get("user_id")),
    )


# Paddle price -> Price.
def _price(obj):
    unit = obj.get("unit_price") or {}
    cycle = obj.get("billing_cycle") or {}
    active = (obj.get("status") == "active" and obj.get("tax_mode") == "internal" and not obj.get("unit_price_overrides")
              and not obj.get("trial_period") and cycle.get("frequency") == 1
              and (obj.get("quantity") or {}).get("maximum") == 1)
    return Price(price_id=str(obj.get("id", "")), amount=int(unit.get("amount") or 0),
                 currency=str(unit.get("currency_code") or "").lower(),
                 period=cycle.get("interval") or "", active=bool(active))


# Check the configured hosted checkout link before inserting the transaction id.
def _hosted_checkout_url():
    url = settings.PADDLE_CHECKOUT_URL
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        if parts.scheme == "https" and host.endswith(".paddle.io") and parts.netloc == host and not (parts.query or parts.fragment):
            if parts.path.startswith("/checkout/"):
                return url
    except ValueError:
        pass
    return ""
