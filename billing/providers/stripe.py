"""Адаптер Stripe: hosted Checkout, Customer Portal, ціни, підписки, вебхуки (офіційна бібліотека `stripe`).

The library talks only to api.stripe.com (a fixed host). Webhook signatures are checked with the library's own
`WebhookSignature.verify_header` (HMAC-SHA256 over "timestamp.body", 5-minute tolerance) BEFORE the body is parsed.
Works with the current API version (the paid-until date sits on the subscription item) and older ones (on the
subscription itself).
"""
import json
import time

import stripe
from django.conf import settings

from .base import (CheckoutSession, InvalidSignature, Price, Provider, ProviderError, ProviderEvent, SubscriptionState,
                   from_timestamp, user_id_from)

# Stripe status -> Subscription.Status. "incomplete" (the first payment is still being made) is not kept at all.
STATUS = {
    "trialing": "trialing",
    "active": "active",
    "past_due": "past_due",
    "unpaid": "past_due",
    "canceled": "canceled",
    "incomplete_expired": "canceled",
    "paused": "expired",
    "incomplete": None,
}
SUBSCRIPTION_EVENTS = {"customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted",
                       "customer.subscription.paused", "customer.subscription.resumed"}
TOLERANCE_SECONDS = 300


# Адаптер Stripe.
class StripeProvider(Provider):
    name = "stripe"

    # Клієнт Stripe з секретним ключем (ключ ніде не друкується).
    def __init__(self):
        self._client = (stripe.StripeClient(settings.STRIPE_SECRET_KEY, max_network_retries=2)
                        if settings.STRIPE_SECRET_KEY else None)

    # Відхиляє API-запит, якщо ключ Stripe ще не заданий.
    @property
    def client(self):
        if self._client is None:
            raise ProviderError("STRIPE_SECRET_KEY is not set")
        return self._client

    # Чи задано обидва секрети.
    def configured(self):
        return bool(settings.STRIPE_SECRET_KEY and settings.STRIPE_WEBHOOK_SECRET)

    # Виконує виклик API і перетворює помилки Stripe на ProviderError без деталей платежу.
    def _call(self, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except stripe.StripeError as error:
            raise ProviderError(f"Stripe: {type(error).__name__}") from error

    # Сесія Checkout у режимі підписки; людина платить на сторінці Stripe.
    def create_checkout(self, *, user, plan, period, customer_id, success_url, cancel_url):
        price = plan.price_id(self.name, period)
        params = {
            "mode": "subscription",
            "line_items": [{"price": price, "quantity": 1}],
            "success_url": success_url,
            "cancel_url": cancel_url,
            "expires_at": int(time.time()) + 31 * 60,
            "client_reference_id": str(user.pk),
            "subscription_data": {"metadata": {"shipmark_user_id": str(user.pk)}},
            "metadata": {"shipmark_user_id": str(user.pk)},
            "adaptive_pricing": {"enabled": False},
            "automatic_tax": {"enabled": settings.STRIPE_AUTOMATIC_TAX},
            "allow_promotion_codes": False,
        }
        if customer_id:
            params["customer"] = customer_id
        session = self._call(self.client.v1.checkout.sessions.create, params)
        confirmed = plan.confirmed_for(self.name)
        if (session.get("amount_total") not in (None, confirmed[period])
                or session.get("currency") != confirmed["currency"]):
            self._call(self.client.v1.checkout.sessions.expire, session["id"])
            raise ProviderError("Stripe: checkout total differs from the listed price")
        return CheckoutSession(session["id"], session["url"])

    # Закриває відкритий Stripe Checkout і розрізняє оплату, яка встигла пройти.
    def expire_checkout(self, checkout_id):
        api = self.client.v1.checkout.sessions
        session = self._call(api.retrieve, checkout_id)
        if session.get("status") == "open":
            try:
                self._call(api.expire, checkout_id)
            except ProviderError:
                session = self._call(api.retrieve, checkout_id)
            else:
                return ""
        if session.get("status") == "expired":
            return ""
        if session.get("status") == "complete" and session.get("subscription"):
            return session["subscription"]
        raise ProviderError("Stripe: checkout has not settled yet")

    # Сесія Customer Portal.
    def create_portal(self, *, customer_id, subscription_id, return_url):
        session = self._call(self.client.v1.billing_portal.sessions.create,
                             {"customer": customer_id, "return_url": return_url})
        return session["url"]

    # Перевіряє підпис Stripe-Signature і повертає одну подію.
    def parse_webhook(self, body, headers):
        signature = headers.get("Stripe-Signature") or ""
        secret = settings.STRIPE_WEBHOOK_SECRET
        if not signature or not secret:
            raise InvalidSignature("missing signature or secret")
        try:
            payload = body.decode("utf-8")
            stripe.WebhookSignature.verify_header(payload, signature, secret, TOLERANCE_SECONDS)
            stamp = int(next((part[2:] for part in signature.split(",") if part.startswith("t=")), ""))
            if abs(time.time() - stamp) > TOLERANCE_SECONDS:
                raise InvalidSignature("timestamp outside the tolerance")
            data = json.loads(payload)
        except (stripe.SignatureVerificationError, UnicodeDecodeError, ValueError) as error:
            raise InvalidSignature(type(error).__name__) from error
        return [self._event(data)]

    # Зводить подію Stripe до ProviderEvent.
    def _event(self, data):
        kind_of = data.get("type", "")
        obj = (data.get("data") or {}).get("object") or {}
        event = ProviderEvent(id=str(data.get("id") or ""), type=kind_of, kind="ignored",
                              occurred_at=from_timestamp(data.get("created")))
        if kind_of in SUBSCRIPTION_EVENTS:
            event.kind = "subscription"
            event.subscription = subscription_state(obj)
        elif kind_of == "checkout.session.completed" and obj.get("mode") == "subscription":
            event.kind = "checkout"
            event.customer_id = obj.get("customer") or ""
            event.subscription_id = obj.get("subscription") or ""
            event.user_id = user_id_from((obj.get("metadata") or {}).get("shipmark_user_id"))
        elif kind_of == "invoice.payment_failed":
            event.kind = "payment_failed"
            event.customer_id = obj.get("customer") or ""
            event.subscription_id = _invoice_subscription(obj)
        elif kind_of == "charge.refunded":
            event.kind = "refund"
            event.customer_id = obj.get("customer") or ""
            event.refund_full = bool(obj.get("refunded"))
            event.invoice_id = obj.get("invoice") or ""
            event.payment_intent_id = obj.get("payment_intent") or ""
        return event

    # Визначає підписку зі Stripe Invoice Payments або посилання в старому Charge.
    def refund_subscription_id(self, event):
        invoice_id = event.invoice_id
        if not invoice_id and event.payment_intent_id:
            result = self._call(self.client.v1.invoice_payments.list, {
                "payment": {"type": "payment_intent", "payment_intent": event.payment_intent_id}, "status": "paid",
            })
            invoices = {payment["invoice"] for payment in result["data"]}
            if len(invoices) != 1 or result.get("has_more"):
                return ""
            invoice_id = invoices.pop()
        return _invoice_subscription(self._call(self.client.v1.invoices.retrieve, invoice_id)) if invoice_id else ""

    # Продукт для цін тарифу (створюється при першій синхронізації).
    def ensure_product(self, plan):
        product = (plan.provider_product_ids or {}).get(self.name)
        if product:
            return product
        created = self._call(self.client.v1.products.create, {"name": plan.name, "metadata": {"plan": plan.code}})
        return created["id"]

    # Нова ціна з повтором щомісяця чи щороку.
    def create_price(self, *, plan, product_id, period, amount, currency):
        price = self._call(self.client.v1.prices.create, {
            "product": product_id, "unit_amount": amount, "currency": currency,
            "recurring": {"interval": period}, "tax_behavior": "inclusive",
            "metadata": {"plan": plan.code, "period": period},
        })
        return _price(price)

    # Робить стару ціну неактивною.
    def archive_price(self, price_id):
        self._call(self.client.v1.prices.update, price_id, {"active": False})

    # Читає ціну.
    def read_price(self, price_id):
        return _price(self._call(self.client.v1.prices.retrieve, price_id, {"expand": ["currency_options"]}))

    # Скасування наприкінці періоду або одразу.
    def cancel(self, subscription_id, *, at_period_end):
        if at_period_end:
            self._call(self.client.v1.subscriptions.update, subscription_id, {"cancel_at_period_end": True})
        else:
            self._call(self.client.v1.subscriptions.cancel, subscription_id)

    # Поточний стан підписки.
    def fetch_subscription(self, subscription_id):
        return subscription_state(self._call(self.client.v1.subscriptions.retrieve, subscription_id))


# Підписка Stripe -> SubscriptionState.
def subscription_state(obj):
    items = ((obj.get("items") or {}).get("data") or [{}])
    item = items[0] if items else {}
    price = item.get("price") or {}
    period_end = obj.get("current_period_end") or item.get("current_period_end")
    if obj.get("cancel_at") and obj.get("status") != "canceled":
        period_end = obj.get("cancel_at")
    metadata = obj.get("metadata") or {}
    return SubscriptionState(
        external_id=str(obj.get("id", "")),
        customer_id=str(obj.get("customer") or ""),
        status=STATUS.get(obj.get("status")),
        period=(price.get("recurring") or {}).get("interval", ""),
        price_id=str(price.get("id") or ""),
        amount=price.get("unit_amount"),
        currency=str(price.get("currency") or ""),
        current_period_end=from_timestamp(period_end),
        cancel_at_period_end=bool(obj.get("cancel_at_period_end") or obj.get("cancel_at")),
        user_id=user_id_from(metadata.get("shipmark_user_id") or metadata.get("user_id")),
    )


# Підписка, до якої належить рахунок (стара й нова форми API).
def _invoice_subscription(invoice):
    if invoice.get("subscription"):
        return str(invoice["subscription"])
    details = ((invoice.get("parent") or {}).get("subscription_details") or {})
    return str(details.get("subscription") or "")


# Ціна Stripe -> Price.
def _price(obj):
    recurring = obj.get("recurring") or {}
    active = (obj.get("active") and obj.get("tax_behavior") == "inclusive" and not obj.get("currency_options")
              and recurring.get("interval_count") == 1 and recurring.get("usage_type") == "licensed")
    return Price(price_id=str(obj["id"]), amount=int(obj.get("unit_amount") or 0), currency=str(obj.get("currency", "")),
                 period=recurring.get("interval") or "", active=bool(active))
