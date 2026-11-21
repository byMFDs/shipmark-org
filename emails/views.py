"""Сторінки пошти: налаштування Notifications, відписка (звичайна й one-click), підтвердження адреси."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from accounts.forms import SETTINGS_SECTIONS
from accounts.models import User
from config.ratelimit import is_limited
from config.site import absolute_url

from . import prefs as mail_prefs
from .forms import NotificationsForm
from .models import EmailOutbox, EmailPreferences
from .outbox import enqueue
from .tokens import confirm_token, matches_address, read_confirm, read_unsubscribe

PRIVATE = "private, no-store"


# 404, коли листи учасникам вимкнено (немає жодного сліду налаштувань пошти).
def _require_enabled():
    if not mail_prefs.enabled():
        raise Http404


# Сторінка «недійсне посилання» (підробка, зіпсований або прострочений токен).
def _invalid(request):
    response = render(request, "emails/invalid_link.html", status=404)
    response["Cache-Control"] = PRIVATE
    return response


# Налаштування листів: адреса з її станом і перемикачі категорій; лише коли пошта ввімкнена.
@login_required
@require_http_methods(["GET", "POST"])
def notifications(request):
    """/settings/notifications/. A new address gets a confirmation email and is used only after the link is opened."""
    _require_enabled()
    user = request.user
    prefs = mail_prefs.editable_prefs(user)
    previous = prefs.custom_email
    form = NotificationsForm(request.POST or None, instance=prefs)
    if request.method == "POST":
        if is_limited("email-settings", user.pk, limit=20, window=600):
            form.add_error(None, _("Too many changes in a short time. Try again in a few minutes."))
        elif form.is_valid():
            prefs = form.save(commit=False)
            if prefs.custom_email and user.email and prefs.custom_email.lower() == user.email.lower():
                prefs.custom_email = ""  # the GitHub address needs no second confirmation
            if prefs.custom_email.lower() != (previous or "").lower():
                prefs.custom_email_confirmed_at = None
            prefs.save()
            if prefs.custom_email and not prefs.custom_email_confirmed_at and prefs.custom_email.lower() != (previous or "").lower():
                enqueue(user, EmailOutbox.Kind.CONFIRM, {"confirm_url": absolute_url(
                    reverse("emails:confirm", args=[confirm_token(user.pk, prefs.custom_email)]))},
                    to_email=prefs.custom_email)
                messages.success(request, _("Saved. Open the link we sent to the new address to start using it."))
            else:
                messages.success(request, _("Saved"))
            return redirect("emails:settings")
    state, email = mail_prefs.address_state(user, prefs)
    response = render(request, "emails/notifications.html", {
        "form": form, "prefs": prefs, "address_state": state, "address": email,
        "github_email": user.email, "sections": SETTINGS_SECTIONS, "section": "notifications",
    })
    response["Cache-Control"] = PRIVATE
    return response


# Відписка від однієї категорії за підписаним посиланням з листа (без входу), з можливістю повернути підписку.
@require_http_methods(["GET", "POST"])
def unsubscribe(request, token):
    """GET shows the state and one button; POST (CSRF-protected) unsubscribes or subscribes again.

    A GET never changes anything: mail scanners open links before people do."""
    data = read_unsubscribe(token)
    if data is None or data[1] not in mail_prefs.CATEGORIES:
        return _invalid(request)
    user = User.objects.filter(pk=data[0], is_active=True).first()
    if user is None:
        return _invalid(request)
    category = data[1]
    prefs = mail_prefs.prefs_for(user)
    if request.method == "POST":
        prefs = mail_prefs.editable_prefs(user)
        setattr(prefs, category, request.POST.get("action") == "subscribe")
        prefs.save(update_fields=[category, "updated_at"])
    response = render(request, "emails/unsubscribe.html", {
        "token": token, "category": category, "category_label": mail_prefs.CATEGORIES[category],
        "subscribed": getattr(prefs, category), "changed": request.method == "POST",
        "enabled": mail_prefs.enabled(),
    })
    response["Cache-Control"] = PRIVATE
    return response


# One-click відписка з поштового клієнта (RFC 8058): POST без CSRF-токена, авторизує лише підписаний токен.
@csrf_exempt
@require_http_methods(["GET", "POST"])
def unsubscribe_one_click(request, token):
    """The List-Unsubscribe target. Mail clients POST "List-Unsubscribe=One-Click" without cookies, so CSRF cannot
    apply; the signed token is the only key and it can only switch one category off. A GET (a client without
    one-click support opening the link) goes to the normal page with its button."""
    data = read_unsubscribe(token)
    if data is None or data[1] not in mail_prefs.CATEGORIES:
        return _invalid(request)
    if request.method == "GET":
        return redirect("emails:unsubscribe", token=token)
    if request.POST.get("List-Unsubscribe") != "One-Click":
        return HttpResponse(status=400)
    user = User.objects.filter(pk=data[0]).first()
    if user is not None:
        prefs = mail_prefs.editable_prefs(user)
        setattr(prefs, data[1], False)
        prefs.save(update_fields=[data[1], "updated_at"])
    return HttpResponse("Unsubscribed.\n", content_type="text/plain; charset=utf-8")


# Підтвердження нової адреси за підписаним посиланням (3 дні): GET показує кнопку, POST підтверджує.
@require_http_methods(["GET", "POST"])
def confirm(request, token):
    _require_enabled()
    data = read_confirm(token)
    if data is None:
        return _invalid(request)
    user_id, fingerprint = data
    prefs = EmailPreferences.objects.filter(user_id=user_id, user__is_active=True).first()
    if prefs is None or not matches_address(prefs.custom_email, fingerprint):
        return _invalid(request)
    done = bool(prefs.custom_email_confirmed_at)
    if request.method == "POST" and not done:
        now = timezone.now()
        current = EmailPreferences.objects.filter(pk=prefs.pk, custom_email=prefs.custom_email)
        if not current.filter(custom_email_confirmed_at__isnull=True).update(
            custom_email_confirmed_at=now, updated_at=now,
        ) and not current.exists():
            return _invalid(request)
        done = True
    response = render(request, "emails/confirm.html", {"done": done})
    response["Cache-Control"] = PRIVATE
    return response
