"""Pro pages: Pricing, payment (redirect to the provider), "Thank you", Settings → Billing, portal, webhook, fake.

Account views are a 404 while billing is off (`billing_on`); buying also needs BILLING_CHECKOUT_OPEN. Pro changes only through webhooks: the "Thank you" page reads
the database and never trusts the redirect it came from. Card details never touch this site.
"""
import json
from functools import wraps
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.exceptions import RequestDataTooBig
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.features import PRO_BADGE, can_use, pro_features_open
from accounts.forms import SETTINGS_SECTIONS
from accounts.roles import can_write
from config.ratelimit import is_limited
from config.site import absolute_url

from . import flags, pricing, services
from .models import BillingCustomer, OpenCheckout, Plan, Subscription

MAX_WEBHOOK_BYTES = 256 * 1024
THANKS_REFRESHES = 20  # about a minute of "Activating…" before the page stops refreshing
STRIPE_PAYMENT_HOSTS = {"checkout.stripe.com", "billing.stripe.com"}
PADDLE_PORTAL_HOSTS = {"customer-portal.paddle.com", "sandbox-customer-portal.paddle.com"}


# Decorator: the route exists only while Pro is on.
def billing_on(view):
    # Check the flag before calling the view.
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not flags.enabled():
            raise Http404
        return view(request, *args, **kwargs)

    return wrapper


# Decorator: the pretend provider works only locally (DEBUG and BILLING_PROVIDER=fake) and with checkout open.
def fake_only(view):
    # Check that the route is served by the local simulation.
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not (flags.enabled() and flags.provider_name() == "fake" and settings.DEBUG):
            raise Http404
        if not flags.checkout_open():
            return redirect("billing:coming_soon")
        return view(request, *args, **kwargs)

    return wrapper


# Data for the Pricing page: plan, amounts for the chosen period, savings.
def _offer(period):
    provider = flags.provider_name()
    plans = pricing.offered_plans(provider)
    if not plans:
        return None
    plan = plans[0]
    prices = plan.confirmed_for(provider)
    saving = pricing.yearly_saving(prices["month"], prices["year"])
    benefits = [line.strip() for line in plan.description.splitlines() if line.strip()]
    return {
        "plan": plan,
        "period": period,
        "currency_label": prices["currency"] if prices["currency"] in pricing.SYMBOLS else "",
        "month": pricing.format_money(prices["month"], prices["currency"]),
        "year": pricing.format_money(prices["year"], prices["currency"]),
        "year_per_month": pricing.format_money(prices["year"] // 12, prices["currency"]),
        "saving": saving,
        "price": pricing.format_money(prices[period], prices["currency"]),
        "token": pricing.offer_token(plan, provider, period),
        "benefits": benefits,
    }


# Pricing page while buying is closed: the same plans without prices; every Pro button leads to "coming soon".
def _pricing_preview(request):
    plan = Plan.objects.filter(is_active=True).order_by("pk").first()
    benefits = [line.strip() for line in plan.description.splitlines() if line.strip()] if plan else []
    return render(request, "billing/pricing.html", {
        "preview": {"name": plan.name if plan else "Shipmark Pro", "benefits": benefits, "open": pro_features_open()},
        "is_pro": can_use(request.user, PRO_BADGE),
    })


# Pricing page: Free versus Pro, a month/year switch (links, no JS), FAQ.
@require_GET
def pricing_page(request):
    if not flags.checkout_open():
        return _pricing_preview(request)
    period = request.GET.get("period")
    period = period if period in Plan.Period.values else "year"
    offer = _offer(period)
    return render(request, "billing/pricing.html", {
        "offer": offer, "period": period, "is_pro": can_use(request.user, PRO_BADGE),
        "grace_days": settings.BILLING_GRACE_DAYS,
    })


# Checkout address: while buying is closed every visit goes to "coming soon" and nothing is bought.
def checkout(request):
    if not flags.checkout_open():
        return redirect("billing:coming_soon")
    return _checkout(request)


# "Subscriptions are coming soon": what Pro will be, and that its tools are free for everyone today.
@require_GET
def coming_soon(request):
    if flags.checkout_open():
        return redirect("billing:pricing")
    return render(request, "billing/coming_soon.html", {"pro_open": pro_features_open()})


# Start a payment: check the plan and period, create a session at the provider, send the person there (303).
@login_required
@require_POST
def _checkout(request):
    user = request.user
    if not can_write(user):
        raise Http404
    provider_name = flags.provider_name()
    offer = pricing.checkout_offer(request.POST.get("offer"), provider_name)
    if offer is None:
        messages.info(request, _("This offer changed or expired. Review the current price before continuing."))
        return redirect("billing:pricing")
    plan, period = offer
    if can_use(user, PRO_BADGE) or services.provider_subscription(user):
        messages.info(request, _("You already have Pro."))
        return redirect("billing:settings")
    if is_limited("billing_checkout", user.pk, limit=10, window=3600):
        messages.error(request, _("Too many attempts. Try again later."))
        return redirect(f"{reverse('billing:pricing')}?period={period}")
    from .providers.base import ProviderError

    try:
        url = services.begin_checkout(
            user, plan, period, provider_name,
            success_url=absolute_url(reverse("billing:thanks")),
            cancel_url=absolute_url(f"{reverse('billing:pricing')}?period={period}"),
        )
    except ProviderError:
        messages.error(request, _("The payment page could not be opened. Nothing was charged. Try again in a minute."))
        return redirect(f"{reverse('billing:pricing')}?period={period}")
    return _provider_redirect(url) if url else redirect("billing:thanks")


# Redirect only to the provider's HTTPS address or to the local fake route.
def _provider_redirect(url):
    provider = flags.provider_name()
    if provider == "fake" and url.startswith("/billing/fake/") and "\\" not in url:
        return HttpResponse(status=303, headers={"Location": url})
    try:
        parts = urlsplit(url)
        host = parts.hostname
        allowed = STRIPE_PAYMENT_HOSTS if provider == "stripe" else set()
        if provider == "paddle":
            checkout_host = urlsplit(settings.PADDLE_CHECKOUT_URL).hostname or ""
            allowed = PADDLE_PORTAL_HOSTS
            if checkout_host.endswith(".paddle.io"):
                allowed = allowed | {checkout_host}
        if host and host in allowed and parts.scheme == "https" and parts.netloc == host:
            return HttpResponse(status=303, headers={"Location": url})
    except ValueError:
        pass
    return HttpResponseBadRequest(_("The payment provider returned an invalid link."))


# "Thank you": state from the database; until the webhook arrives, "Activating…" with a page refresh (meta refresh).
@billing_on
@login_required
@require_GET
def thanks(request):
    try:
        attempt = max(0, min(int(request.GET.get("n", "0")), THANKS_REFRESHES))
    except ValueError:
        attempt = 0
    live = services.live_subscription(request.user)
    active = can_use(request.user, PRO_BADGE)
    response = render(request, "billing/thanks.html", {
        "live": live, "active": active, "attempt": attempt,
        "refresh_url": f"{reverse('billing:thanks')}?n={attempt + 1}" if not active and attempt < THANKS_REFRESHES else "",
    })
    response["Cache-Control"] = "private, no-store"
    return response


# Settings → Billing: current plan, state, dates, actions, history; the Pro mark switch.
@billing_on
@login_required
@require_http_methods(["GET", "POST"])
def settings_page(request):
    user = request.user
    if request.method == "POST":
        if not can_write(user) or not can_use(user, PRO_BADGE):
            raise Http404
        if is_limited("billing_badge", user.pk, limit=20, window=3600):
            messages.error(request, _("Too many attempts. Try again later."))
            return redirect("billing:settings")
        user.show_pro_badge = request.POST.get("show_pro_badge") == "on"
        user.save(update_fields=["show_pro_badge"])
        messages.success(request, _("Saved"))
        return redirect("billing:settings")
    live = services.live_subscription(user)
    provider_sub = services.provider_subscription(user)
    history = list(Subscription.objects.select_related("plan").filter(user=user).exclude(pk=getattr(live, "pk", None))[:12])
    customer = BillingCustomer.objects.filter(user=user, provider=flags.provider_name()).first()
    amount = pricing.format_money(live.amount, live.currency) if live and live.amount is not None else ""
    response = render(request, "billing/settings.html", {
        "sections": SETTINGS_SECTIONS, "section": "billing",
        "live": live, "is_pro": can_use(user, PRO_BADGE), "history": history, "amount": amount,
        "has_portal": bool(customer),
        "can_cancel": bool(provider_sub and not provider_sub.cancel_at_period_end),
        "show_badge_setting": can_use(user, PRO_BADGE),
    })
    response["Cache-Control"] = "private, no-store"
    return response


# Provider portal: card, invoices, cancellation.
@billing_on
@login_required
@require_POST
def portal(request):
    from .providers import get_provider
    from .providers.base import ProviderError

    customer = BillingCustomer.objects.filter(user=request.user, provider=flags.provider_name()).first()
    if customer is None:
        raise Http404
    live = services.provider_subscription(request.user, provider=customer.provider)
    try:
        url = get_provider().create_portal(customer_id=customer.external_id,
                                           subscription_id=live.external_id if live else "",
                                           return_url=absolute_url(reverse("billing:settings")))
    except ProviderError:
        url = ""
    if not url:
        messages.error(request, _("The billing portal could not be opened. Try again in a minute."))
        return redirect("billing:settings")
    return _provider_redirect(url)


# Cancel at the end of the period: a request to the provider; the state changes when the webhook arrives.
@billing_on
@login_required
@require_POST
def cancel(request):
    from .providers import get_provider
    from .providers.base import ProviderError

    live = services.provider_subscription(request.user)
    if live is None or live.cancel_at_period_end:
        raise Http404
    if is_limited("billing_cancel", request.user.pk, limit=10, window=3600):
        messages.error(request, _("Too many attempts. Try again later."))
        return redirect("billing:settings")
    try:
        get_provider(live.provider).cancel(live.external_id, at_period_end=True)
    except ProviderError:
        messages.error(request, _("The cancellation did not go through. Nothing changed. Try again, or use Manage subscription."))
        return redirect("billing:settings")
    messages.success(request, _("Cancellation sent. Pro stays until the end of the paid period; this page shows it once the payment provider confirms."))
    return redirect("billing:settings")


# Provider webhook: POST only, no CSRF (the provider's signature replaces it), size limit, signature checked BEFORE processing.
@csrf_exempt
@require_POST
def webhook(request, provider):
    if not flags.enabled() or provider != flags.provider_name():
        raise Http404
    try:
        length = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    if length > MAX_WEBHOOK_BYTES:
        return HttpResponse(status=413)
    try:
        body = request.body
    except RequestDataTooBig:
        return HttpResponse(status=413)
    if len(body) > MAX_WEBHOOK_BYTES:
        return HttpResponse(status=413)
    from .providers.base import InvalidSignature
    from .webhooks import ProcessingError, receive

    try:
        results = receive(provider, body, request.headers)
    except InvalidSignature:
        return HttpResponse(status=400)
    except ProcessingError:
        return HttpResponse(status=500)
    return HttpResponse(json.dumps({"ok": True, "results": results}), content_type="application/json")


# Pretend payment (local only): "Pay" and "Cancel" buttons; paying sends signed webhooks.
@fake_only
@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def fake_checkout(request, token):
    from .providers import fake

    try:
        data = signing.loads(token, salt=fake.CHECKOUT_SALT, max_age=3600)
    except signing.BadSignature as error:
        raise Http404 from error
    if data.get("u") != request.user.pk:
        raise Http404
    offer = pricing.checkout_offer(data.get("offer"), "fake")
    if offer is None:
        raise Http404
    plan, period = offer
    if request.method == "POST":
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        action = request.POST.get("action")
        if action not in ("pay", "pay_later"):
            return redirect(f"{reverse('billing:pricing')}?period={period}")
        if not can_write(request.user) or not OpenCheckout.objects.select_for_update().filter(
            user=request.user, provider="fake", external_id=data.get("id"), expires_at__gt=timezone.now(),
        ).exists():
            raise Http404
        if (services.live_subscription(request.user, source=Subscription.Source.PROVIDER)
                or request.session.get("fake_pending_subscription")):
            return redirect("billing:settings")
        customer_id = f"fake_cus_{request.user.pk}"
        sub = fake.new_subscription_data(request.user, plan, period, customer_id)
        fake.deliver("checkout", "checkout.completed", {"id": sub["id"], "customer": customer_id,
                                                        "user_id": request.user.pk})
        if action == "pay":
            fake.deliver("subscription", "subscription.created", sub)
        else:
            request.session["fake_pending_subscription"] = sub
        return redirect("billing:thanks")
    prices = plan.confirmed_for("fake") or {}
    return render(request, "billing/fake_checkout.html", {
        "plan": plan, "period": period,
        "price": pricing.format_money(prices.get(period), prices.get("currency", plan.currency)),
    })


# Pretend portal (local only): cancel, renew, failed payment, end, refund.
@fake_only
@login_required
@require_http_methods(["GET", "POST"])
def fake_portal(request):
    from .providers import fake

    pending = request.session.get("fake_pending_subscription")
    if pending and request.method == "POST" and request.POST.get("action") == "deliver_pending":
        fake.deliver("subscription", "subscription.created", pending)
        del request.session["fake_pending_subscription"]
        return redirect("billing:thanks")
    live = services.live_subscription(request.user, source=Subscription.Source.PROVIDER, provider="fake")
    if request.method == "POST" and live is not None and live.provider == "fake":
        action = request.POST.get("action")
        data = fake.data_from(live)
        now = int(timezone.now().timestamp())
        if action == "cancel":
            data["cancel_at_period_end"] = True
            fake.deliver("subscription", "subscription.updated", data)
        elif action == "resume":
            data["cancel_at_period_end"] = False
            fake.deliver("subscription", "subscription.updated", data)
        elif action == "fail":
            fake.deliver("payment_failed", "payment.failed", {"id": live.external_id, "customer": live.customer_id})
        elif action == "recover":
            data["status"] = "active"
            fake.deliver("subscription", "subscription.updated", data)
        elif action == "renew":
            data["status"] = "active"
            data["period_end"] = data["period_end"] + (365 if live.period == "year" else 30) * 86400
            fake.deliver("subscription", "subscription.updated", data)
        elif action == "end":
            data["status"] = "canceled"
            data["period_end"] = now
            fake.deliver("subscription", "subscription.deleted", data)
        elif action == "refund":
            fake.deliver("refund", "refund.approved", {"id": live.external_id, "customer": live.customer_id,
                                                       "refund_full": True})
        return redirect("billing:fake_portal")
    return render(request, "billing/fake_portal.html", {"live": live,
                                                        "pending": bool(request.session.get("fake_pending_subscription"))})
