"""Хто може отримати лист і куди: прапорець, категорії, адреса, блокування, недоставні адреси."""
from django.conf import settings
from django.utils.translation import gettext_lazy as _

from moderation.visibility import is_hidden_user

from .models import EmailOutbox, EmailPreferences

Kind = EmailOutbox.Kind

# Category of each email: the preference that switches it off and what the unsubscribe link stops.
# None = transactional (address confirmation): sent because the person asked for it, no unsubscribe.
CATEGORY = {
    Kind.DIGEST: "digest",
    Kind.DOMAIN_LOST: "project_alerts",
    Kind.SITE_DOWN: "project_alerts",
    Kind.SITE_UP: "project_alerts",
    Kind.STEADY_EARNED: "project_alerts",
    Kind.STEADY_LOST: "project_alerts",
    Kind.FOLLOWERS: "new_followers",
    Kind.CONFIRM: None,
    # Shipmark Pro: transactional (about a payment the person made), sent whatever the digest settings say.
    Kind.BILLING_ACTIVATED: None,
    Kind.BILLING_PAYMENT_FAILED: None,
    Kind.BILLING_ENDED: None,
}
CATEGORIES = {
    "digest": _("Weekly digest"),
    "project_alerts": _("Project status"),
    "new_followers": _("New followers"),
    "news": _("Shipmark news"),
}


# Чи ввімкнено листи учасникам узагалі.
def enabled():
    return bool(settings.EMAIL_NOTIFICATIONS_ENABLED)


# Налаштування людини; якщо рядка ще немає — незбережені значення за замовчуванням.
def prefs_for(user):
    try:
        return user.email_prefs
    except EmailPreferences.DoesNotExist:
        return EmailPreferences(user=user)


# Налаштування для зміни: створює рядок, якщо його ще немає.
def editable_prefs(user):
    prefs, _created = EmailPreferences.objects.get_or_create(user=user)
    return prefs


# Адреса для листів: підтверджена власна або адреса акаунта з GitHub.
def address(user, prefs=None):
    prefs = prefs or prefs_for(user)
    if prefs.custom_email and prefs.custom_email_confirmed_at:
        return prefs.custom_email
    return user.email or ""


# Чи адресу позначено як недоставну (жорстка відмова або скарга).
def is_undeliverable(prefs, email):
    return bool(email and prefs.undeliverable_email and prefs.undeliverable_email.lower() == email.lower())


# Чи людині не можна надсилати нічого: неактивна, системний акаунт, призупинена чи забанена.
def blocked(user):
    return user is None or not user.is_active or user.is_system_account or is_hidden_user(user)


# Адреса, на яку можна надіслати лист цієї категорії, або "" (заблоковані, системні, без адреси, відписані).
def recipient(user, category, prefs=None):
    """The address to use for an email of `category`, or "" when nothing may be sent to this person."""
    if blocked(user):
        return ""
    prefs = prefs or prefs_for(user)
    if category and not getattr(prefs, category):
        return ""
    email = address(user, prefs)
    if not email or is_undeliverable(prefs, email):
        return ""
    return email


# Стан адреси для сторінки налаштувань: active / pending / undeliverable / missing.
def address_state(user, prefs=None):
    prefs = prefs or prefs_for(user)
    email = address(user, prefs)
    if prefs.custom_email and not prefs.custom_email_confirmed_at:
        return "pending", email
    if not email:
        return "missing", ""
    if is_undeliverable(prefs, email):
        return "undeliverable", email
    return "active", email
