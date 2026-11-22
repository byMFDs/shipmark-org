"""Who can get an email and where: the flag, categories, address, blocks, undeliverable addresses."""
from django.conf import settings
from django.utils.translation import gettext_lazy as _

from billing import flags as billing_flags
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


# Whether emails to members are on at all.
def enabled():
    return bool(settings.EMAIL_NOTIFICATIONS_ENABLED)


# Check the feature flag before queueing or sending an email.
def kind_enabled(kind):
    return enabled() and (kind not in EmailOutbox.BILLING_KINDS or billing_flags.enabled())


# The person's settings; if there is no row yet, unsaved default values.
def prefs_for(user):
    try:
        return user.email_prefs
    except EmailPreferences.DoesNotExist:
        return EmailPreferences(user=user)


# Settings for editing: creates the row if it does not exist yet.
def editable_prefs(user):
    prefs, _created = EmailPreferences.objects.get_or_create(user=user)
    return prefs


# Address for emails: a confirmed custom one, or the account address from GitHub.
def address(user, prefs=None):
    prefs = prefs or prefs_for(user)
    if prefs.custom_email and prefs.custom_email_confirmed_at:
        return prefs.custom_email
    return user.email or ""


# Whether the address is marked undeliverable (hard bounce or complaint).
def is_undeliverable(prefs, email):
    return bool(email and prefs.undeliverable_email and prefs.undeliverable_email.lower() == email.lower())


# Whether nothing may be sent to the person: inactive, system account, suspended or banned.
def blocked(user):
    return user is None or not user.is_active or user.is_system_account or is_hidden_user(user)


# The address an email of this category can go to, or "" (blocked, system, no address, unsubscribed).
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


# Address state for the settings page: active / pending / undeliverable / missing.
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
