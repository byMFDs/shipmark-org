"""Subscription life cycle: applying provider events, manual Pro, cancellation, daily reconciliation, emails.

Rules:
- A provider subscription changes ONLY through `apply_event` (called by the webhook pipeline after the signature
  check) and `billing_maintenance` (expiry, re-sync from the provider's API). Never from a redirect after checkout.
- Events can arrive late or twice: `last_event_at` keeps the newest applied time, an older event is "stale" and changes
  nothing; BillingEvent makes a second delivery a no-op (webhooks.py).
- A failed payment keeps Pro for BILLING_GRACE_DAYS (past_due); the provider keeps retrying the card meanwhile.
- A full refund ends Pro at once and cancels the subscription at the provider.
- Emails (activated, payment failed, ended) are transactional: enqueued in the same transaction when
  EMAIL_NOTIFICATIONS_ENABLED is on, whatever the person's digest settings.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from moderation import audit

from .models import BillingCustomer, OpenCheckout, Plan, Subscription

S = Subscription.Status


# The plan for a provider price id (current or archived; compared with every known id).
def plan_for_price(provider, price_id):
    for plan in Plan.objects.all():
        ids = (plan.provider_price_ids or {}).get(provider) or {}
        history = ((plan.provider_price_ids or {}).get(f"{provider}_history") or [])
        if price_id and (price_id in ids.values() or price_id in history):
            return plan
    return None


# The person by the id in the metadata or by the provider customer.
def _resolve_user(provider, user_id, customer_id):
    User = get_user_model()
    link = BillingCustomer.objects.filter(provider=provider, external_id=customer_id).first() if customer_id else None
    if link and user_id and link.user_id != user_id:
        raise ValueError("billing customer belongs to a different user")
    owner_id = user_id or (link.user_id if link else None)
    return User.objects.select_for_update().filter(pk=owner_id).first() if owner_id else None


# Remember the provider customer without reassigning it to another person.
def remember_customer(user, provider, customer_id):
    if not customer_id:
        return
    customer, _ = BillingCustomer.objects.get_or_create(provider=provider, external_id=customer_id, defaults={"user": user})
    if customer.user_id != user.pk:
        raise ValueError("billing customer belongs to a different user")


# Under an account lock, reuse an open payment or close it before a new one.
@transaction.atomic
def begin_checkout(user, plan, period, provider_name, *, success_url, cancel_url):
    from . import pricing
    from .providers import get_provider
    from .providers.base import ProviderError

    get_user_model().objects.select_for_update().get(pk=user.pk)
    if provider_subscription(user):
        return ""
    provider = get_provider(provider_name)
    if not provider.configured():
        raise ProviderError("provider not configured")
    confirmed = plan.confirmed_for(provider_name)
    price_id = plan.price_id(provider_name, period)
    pricing.validate_price(provider.read_price(price_id), price_id, period, confirmed[period], confirmed["currency"])
    now = timezone.now()
    pending = OpenCheckout.objects.filter(user=user).first()
    if pending:
        if (pending.provider == provider_name and pending.price_id == price_id and pending.expires_at > now):
            return pending.url
        if get_provider(pending.provider).expire_checkout(pending.external_id):
            return ""
    customer = BillingCustomer.objects.filter(user=user, provider=provider_name).first()
    session = provider.create_checkout(
        user=user, plan=plan, period=period, customer_id=customer.external_id if customer else "",
        success_url=success_url, cancel_url=cancel_url,
    )
    if not session.id or not session.url or len(session.url) > 2000:
        raise ProviderError("invalid checkout session")
    OpenCheckout.objects.update_or_create(user=user, defaults={
        "provider": provider_name, "external_id": session.id, "price_id": price_id, "url": session.url,
        "expires_at": now + timedelta(minutes=30),
    })
    return session.url


# Apply one provider event; return (result, subscription or None).
def apply_event(provider, event):
    """Outcome: "processed", "ignored" or "stale". Raises when the event cannot be applied yet (an unknown customer):
    the webhook answers 500 and the provider delivers it again later."""
    if event.kind == "checkout":
        if not event.user_id:
            return "ignored", None
        user = _resolve_user(provider, event.user_id, event.customer_id)
        if user is None:
            return "ignored", None
        remember_customer(user, provider, event.customer_id)
        if event.subscription:
            return apply_state(provider, event.subscription, event.occurred_at)
        return "processed", None
    if event.kind == "subscription" and event.subscription:
        return apply_state(provider, event.subscription, event.occurred_at)
    if event.kind == "payment_failed":
        return payment_failed(provider, event)
    if event.kind == "refund":
        return refunded(provider, event)
    return "ignored", None


# Apply the subscription state if the event is not older than the saved state.
def apply_state(provider, state, occurred_at, *, authoritative=False):
    now = timezone.now()
    if not state.external_id:
        raise ValueError("subscription without an id")
    if state.status not in S.values:
        return "ignored", None
    subscriptions = Subscription.objects.select_for_update().filter(provider=provider, external_id=state.external_id)
    sub = subscriptions.first()
    plan = plan_for_price(provider, state.price_id) if state.price_id and (sub is None or state.price_id != sub.price_id) else None
    if sub is None:
        if plan is None:
            return "ignored", None
        user = _resolve_user(provider, state.user_id, state.customer_id)
        if user is None:
            if state.user_id:
                return "ignored", None  # the local account has been deleted
            raise LookupError("subscription for an unknown customer")
        # Recheck after locking the owner because a concurrent first event may have inserted it.
        sub = subscriptions.first()
        if sub is None:
            sub = Subscription(user=user, provider=provider, external_id=state.external_id,
                               source=Subscription.Source.PROVIDER, started_at=occurred_at or now)
    previous = None
    if sub.pk:
        if ((state.user_id and sub.user_id != state.user_id)
                or (state.customer_id and sub.customer_id and state.customer_id != sub.customer_id)):
            raise ValueError("subscription belongs to a different customer")
        if sub.status == S.CANCELED and state.status != S.CANCELED:
            return "stale", sub
        if not authoritative and sub.last_event_at:
            if occurred_at < sub.last_event_at:
                return "stale", sub
            if occurred_at == sub.last_event_at and provider == "stripe" and state.status != S.CANCELED:
                from .providers import get_provider

                state = get_provider(provider).fetch_subscription(sub.external_id)
                if state is None or state.status not in S.values:
                    raise LookupError("current subscription state is unavailable")
                plan = plan_for_price(provider, state.price_id) if state.price_id else None
        previous = sub.status
    sub.status = state.status
    sub.customer_id = state.customer_id or sub.customer_id
    sub.period = state.period or sub.period
    if state.price_id:
        sub.price_id = state.price_id
        sub.plan = plan or sub.plan
    if state.amount is not None:
        sub.amount, sub.currency = state.amount, (state.currency or sub.currency)[:3]
    sub.current_period_end = state.current_period_end or sub.current_period_end
    sub.cancel_at_period_end = state.cancel_at_period_end
    _set_grace_and_end(sub, previous, occurred_at or now)
    if not authoritative:
        sub.last_event_at = occurred_at
    sub.save()
    if previous is None and sub.is_live:
        OpenCheckout.objects.filter(user_id=sub.user_id, provider=provider).delete()
    remember_customer(sub.user, provider, sub.customer_id)
    _after_change(sub, previous)
    return "processed", sub


# Grace period after a failed payment, and the end date.
def _set_grace_and_end(sub, previous, occurred_at):
    if sub.status == S.PAST_DUE:
        if previous != S.PAST_DUE or sub.grace_until is None:
            sub.grace_until = occurred_at + timedelta(days=settings.BILLING_GRACE_DAYS)
    else:
        sub.grace_until = None
    if sub.status in (S.CANCELED, S.EXPIRED):
        sub.ended_at = sub.ended_at or occurred_at
        sub.cancel_at_period_end = False
    else:
        sub.ended_at = None


# The payment failed: past_due with a grace period (if the subscription is not in that state yet).
def payment_failed(provider, event):
    if not event.subscription_id:
        return "ignored", None
    sub = Subscription.objects.select_for_update().filter(provider=provider, external_id=event.subscription_id).first()
    if sub is None:
        raise LookupError("payment failure arrived before its subscription")
    if event.customer_id and event.customer_id != sub.customer_id:
        raise ValueError("failed payment belongs to a different customer")
    occurred_at = event.occurred_at
    if sub.last_event_at and occurred_at <= sub.last_event_at:
        if provider == "stripe" and occurred_at == sub.last_event_at and sub.status in (S.ACTIVE, S.TRIALING):
            from .providers import get_provider

            state = get_provider(provider).fetch_subscription(sub.external_id)
            if state is None or state.status not in S.values:
                raise LookupError("current subscription state is unavailable")
            return apply_state(provider, state, occurred_at, authoritative=True)
        return "stale", sub
    if sub.status in (S.ACTIVE, S.TRIALING):
        previous = sub.status
        sub.status = S.PAST_DUE
        _set_grace_and_end(sub, previous, occurred_at)
        _after_change(sub, previous)
    if sub.status == S.PAST_DUE:
        sub.last_event_at = occurred_at
        sub.save()
    return "processed", sub


# Full refund: Pro ends at once, and the subscription is cancelled at the provider.
def refunded(provider, event):
    from .providers import get_provider

    adapter = get_provider(provider)
    sub_id = adapter.refund_subscription_id(event)
    if not sub_id:
        return "ignored", None
    sub = Subscription.objects.select_for_update().filter(provider=provider, external_id=sub_id).first()
    if sub is None:
        raise LookupError("refund arrived before its subscription")
    if event.customer_id and sub.customer_id != event.customer_id:
        raise ValueError("refund belongs to a different customer")
    audit.log("billing.refund", sub, full=event.refund_full)
    if not event.refund_full or sub.status == S.CANCELED:
        return "processed", sub
    if sub.last_event_at and event.occurred_at < sub.last_event_at:
        return "stale", sub
    _cancel_now(adapter, sub.external_id)
    previous = sub.status
    sub.status = S.CANCELED
    _set_grace_and_end(sub, previous, event.occurred_at)
    sub.last_event_at = event.occurred_at
    sub.save()
    _after_change(sub, previous)
    return "processed", sub


# After a state change: AuditLog and a queued email in the same transaction.
def _after_change(sub, previous):
    if previous == sub.status:
        return
    audit.log(f"billing.subscription.{sub.status}", sub, previous=previous or "", source=sub.source)
    kind = _email_kind(previous, sub.status)
    if kind:
        _email(sub, kind)


# Which email to send for a state change (or None).
def _email_kind(previous, status):
    from emails.models import EmailOutbox

    live = (S.ACTIVE, S.TRIALING)
    if status in live and previous not in (*live, S.PAST_DUE):
        return EmailOutbox.Kind.BILLING_ACTIVATED
    if status == S.PAST_DUE and previous != S.PAST_DUE:
        return EmailOutbox.Kind.BILLING_PAYMENT_FAILED
    if status in (S.CANCELED, S.EXPIRED) and previous in Subscription.LIVE_STATUSES:
        return EmailOutbox.Kind.BILLING_ENDED
    return None


# Queue a subscription email (mail checks the flag and the address itself).
def _email(sub, kind):
    from config.site import absolute_url
    from django.urls import reverse
    from emails.outbox import enqueue

    from . import flags

    enqueue(sub.user, kind, {
        "plan_name": sub.plan.name if sub.plan else "Shipmark Pro",
        "period_end": sub.current_period_end,
        "grace_until": sub.grace_until,
        "billing_url": absolute_url(reverse("billing:settings")),
        "pricing_url": absolute_url(reverse(flags.buy_route())),
    })


# Grant Pro by hand until a date; AuditLog entry.
def grant_manual(user, plan, until, note, actor):
    with transaction.atomic():
        sub = Subscription.objects.create(
            user=user, plan=plan, status=S.ACTIVE, source=Subscription.Source.MANUAL, current_period_end=until,
            note=note[:200], granted_by=actor if getattr(actor, "pk", None) else None,
        )
        audit.log("billing.manual.granted", sub, actor=actor, until=until.isoformat(), note=note[:200],
                  plan=plan.code if plan else "")
    return sub


# Cancel a manual Pro right away; AuditLog entry.
def revoke_manual(sub, actor):
    if sub.source != Subscription.Source.MANUAL or not sub.is_live:
        return False
    previous = sub.status
    sub.status = S.EXPIRED
    sub.ended_at = timezone.now()
    sub.save(update_fields=["status", "ended_at", "updated_at"])
    audit.log("billing.manual.revoked", sub, actor=actor, previous=previous)
    return True


# The person's live subscription (for the Billing page and actions), the newest.
def live_subscription(user, *, source=None, provider=None):
    from .models import granting_q

    qs = Subscription.objects.select_related("plan").filter(user=user, status__in=Subscription.LIVE_STATUSES)
    if source:
        qs = qs.filter(source=source)
    if provider:
        qs = qs.filter(provider=provider)
    return qs.annotate(granting=granting_q(timezone.now())).order_by("-granting", "-started_at", "-pk").first()


# Find the subscription that the provider may still renew or try to charge.
def provider_subscription(user, provider=None):
    qs = Subscription.objects.filter(user=user, source=Subscription.Source.PROVIDER).exclude(status=S.CANCELED)
    if provider:
        qs = qs.filter(provider=provider)
    return qs.first()


# Before account deletion: cancel live subscriptions at the provider right away (an error stops the deletion).
def cancel_for_deletion(user):
    """Cancel every live provider subscription now. Raises ProviderError when a provider refuses, so the account is
    not deleted while it is still being charged. Returns the number cancelled."""
    from .providers import get_provider
    pending = OpenCheckout.objects.filter(user=user).first()
    subscriptions = set(Subscription.objects.filter(user=user, source=Subscription.Source.PROVIDER).exclude(
        status=S.CANCELED,
    ).exclude(external_id="").values_list("provider", "external_id"))
    if pending:
        external_id = get_provider(pending.provider).expire_checkout(pending.external_id)
        if external_id:
            subscriptions.add((pending.provider, external_id))
    for provider, external_id in sorted(subscriptions):
        _cancel_now(get_provider(provider), external_id)
    return len(subscriptions)


# Accept an already cancelled subscription when retrying after a network error.
def _cancel_now(adapter, subscription_id):
    from .providers.base import ProviderError

    try:
        adapter.cancel(subscription_id, at_period_end=False)
    except ProviderError:
        state = adapter.fetch_subscription(subscription_id)
        if not state or state.status != S.CANCELED:
            raise


# Daily reconciliation: end what expired, re-read differences from the provider; idempotent.
def maintenance(now=None, fetch=True):
    """Returns a dict of counts. Safe to run any number of times a day."""
    now = now or timezone.now()
    counts = {"manual_expired": 0, "grace_expired": 0, "period_ended": 0, "resynced": 0, "errors": 0}
    for sub in Subscription.objects.filter(source=Subscription.Source.MANUAL, status__in=Subscription.LIVE_STATUSES,
                                           current_period_end__lte=now):
        counts["manual_expired"] += _end(sub, S.EXPIRED, now, "billing.manual.expired")
    if fetch:
        for sub in Subscription.objects.filter(source=Subscription.Source.PROVIDER, status=S.EXPIRED):
            if _resync(sub):
                counts["resynced"] += 1
            else:
                counts["errors"] += 1
    for sub in Subscription.objects.filter(source=Subscription.Source.PROVIDER, status=S.PAST_DUE, grace_until__lte=now):
        if fetch and _resync(sub):
            counts["resynced"] += 1
            sub.refresh_from_db()
            if sub.status != S.PAST_DUE or (sub.grace_until and sub.grace_until > now):
                continue
        elif fetch:
            counts["errors"] += 1
        counts["grace_expired"] += _end(sub, S.EXPIRED, now, "billing.grace.expired")
    stale_before = now - timedelta(days=2)
    for sub in Subscription.objects.filter(source=Subscription.Source.PROVIDER,
                                           status__in=(S.ACTIVE, S.TRIALING), current_period_end__lt=stale_before):
        if fetch and _resync(sub):
            counts["resynced"] += 1
            sub.refresh_from_db()
            if sub.grants_pro(now):
                continue
        elif fetch:
            counts["errors"] += 1
        if sub.status in (S.ACTIVE, S.TRIALING) and not sub.grants_pro(now):
            counts["period_ended"] += _end(sub, S.EXPIRED, now, "billing.period.ended")
    return counts


# Re-read a subscription from the provider; True if it worked.
def _resync(sub):
    from .providers import get_provider
    from .providers.base import ProviderError

    try:
        state = get_provider(sub.provider).fetch_subscription(sub.external_id)
    except (ProviderError, LookupError):
        return False
    if state is None or state.status is None:
        return False
    if sub.status == S.EXPIRED and (state.status == S.PAST_DUE or (
        state.status in (S.ACTIVE, S.TRIALING) and state.current_period_end and state.current_period_end <= timezone.now()
    )):
        return True
    with transaction.atomic():
        latest = Subscription.objects.select_for_update().filter(pk=sub.pk, updated_at=sub.updated_at).first()
        if latest is None:
            return True  # a newer webhook was already applied while the API was being read
        apply_state(sub.provider, state, latest.last_event_at, authoritative=True)
    return True


# End a subscription with an AuditLog entry and an email.
def _end(sub, status, now, action):
    with transaction.atomic():
        sub = Subscription.objects.select_for_update().filter(pk=sub.pk, updated_at=sub.updated_at).first()
        if sub is None:
            return False
        previous = sub.status
        sub.status = status
        sub.ended_at = sub.ended_at or now
        sub.grace_until = None
        sub.cancel_at_period_end = False
        sub.save(update_fields=["status", "ended_at", "grace_until", "cancel_at_period_end", "updated_at"])
        audit.log(action, sub, previous=previous)
        kind = _email_kind(previous, status)
        if kind:
            _email(sub, kind)
        return True
