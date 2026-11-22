"""Add an email to the queue: check the flag and category, render HTML and text in the person's language, set headers.

Nothing here sends: events (checks, follows, the digest command) only add rows to EmailOutbox, and
`send_email_queue` sends them. Every email to a member carries an unsubscribe link for its category and the
List-Unsubscribe / List-Unsubscribe-Post headers (RFC 8058 one-click). No tracking pixels, no redirecting links:
every link points straight at the page it names.
"""
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from config import branding
from config.site import absolute_url

from . import prefs as mail_prefs
from .models import EmailOutbox
from .tokens import unsubscribe_token

Kind = EmailOutbox.Kind


# Subject of each email kind (rendered in the person's language).
def subject_for(kind, context):
    name = context.get("project_name", "")
    subjects = {
        Kind.DIGEST: _("Your week on %(site)s · Week %(week)s") % {"site": branding.SITE_NAME, "week": context.get("week_number", "")},
        Kind.DOMAIN_LOST: _("%(project)s: the domain is no longer verified") % {"project": name},
        Kind.SITE_DOWN: _("%(project)s is not answering") % {"project": name},
        Kind.SITE_UP: _("%(project)s is back up") % {"project": name},
        Kind.STEADY_EARNED: _("%(project)s earned Steady") % {"project": name},
        Kind.STEADY_LOST: _("%(project)s lost Steady") % {"project": name},
        Kind.FOLLOWERS: _("New followers on %(site)s") % {"site": branding.SITE_NAME},
        Kind.CONFIRM: _("Confirm your email address for %(site)s") % {"site": branding.SITE_NAME},
        Kind.BILLING_ACTIVATED: _("Your %(plan)s is active") % {"plan": context.get("plan_name", "")},
        Kind.BILLING_PAYMENT_FAILED: _("Your %(plan)s payment did not go through") % {"plan": context.get("plan_name", "")},
        Kind.BILLING_ENDED: _("Your %(plan)s has ended") % {"plan": context.get("plan_name", "")},
    }
    return subjects[kind]


# Email language: the person's saved language, or English.
def language_for(user):
    return user.preferred_language or "en"


# Render the subject, HTML and text of one email in the person's language; return (subject, text, html, headers).
def render_email(user, kind, context, language=None):
    """Subject, plain text, HTML and headers of one email, in the person's language."""
    language = language or language_for(user)
    category = mail_prefs.CATEGORY[kind]
    with translation.override(language):
        unsubscribe = ""
        headers = {}
        if category:
            token = unsubscribe_token(user.pk, category)
            unsubscribe = absolute_url(reverse("emails:unsubscribe", args=[token]))
            one_click = absolute_url(reverse("emails:unsubscribe_one_click", args=[token]))
            headers = {"List-Unsubscribe": f"<{one_click}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
        full = {
            **context,
            "user": user,
            "kind": kind,
            "lang": language,
            "site_name": branding.SITE_NAME,
            "site_url": absolute_url("/"),
            "settings_url": absolute_url(reverse("emails:settings")),
            "unsubscribe_url": unsubscribe,
            "category": category,
            "billing_mail": kind in EmailOutbox.BILLING_KINDS,
            "category_label": str(mail_prefs.CATEGORIES[category]) if category else "",
            "year": timezone.now().year,
        }
        subject = subject_for(kind, full)
        full["subject"] = subject
        text = render_to_string(f"emails/mail/{kind}.txt", full).strip() + "\n"
        html = render_to_string(f"emails/mail/{kind}.html", full)
    return subject, text, html, headers


# Queue an email if mail is on and the person can receive it; otherwise None.
def enqueue(user, kind, context=None, project=None, to_email=None):
    """Queue one email for `user`. Returns the EmailOutbox row, or None when nothing may be sent.

    `to_email` is only for the address confirmation, which goes to the address being confirmed."""
    if not mail_prefs.kind_enabled(kind):
        return None
    category = mail_prefs.CATEGORY[kind]
    address = to_email or mail_prefs.recipient(user, category)
    if not address:
        return None
    language = language_for(user)
    subject, text, html, headers = render_email(user, kind, context or {}, language)
    return EmailOutbox.objects.create(
        user=user, project=project, to_email=address, kind=kind, language=language,
        subject=subject[:200], body_text=text, body_html=html, headers=headers,
    )
