"""Provider webhook handler (anymail tracking): a hard bounce or a complaint makes the address undeliverable.

Anymail checks the webhook's basic-auth secret (ANYMAIL["WEBHOOK_SECRET"]) before this runs; the routes exist only
when ANYMAIL_WEBHOOK_SECRET is set (emails/urls.py). "bounced" in anymail is a permanent bounce (temporary ones are
"deferred"), "rejected" means the provider refused to send to the address, "complained" is a spam report. The
address is marked on every account that sends to it, and its queued emails are cancelled.
"""
import logging

from anymail.signals import tracking
from django.db.models import Q
from django.dispatch import receiver
from django.utils import timezone

from accounts.models import User

from .models import EmailOutbox, EmailPreferences

logger = logging.getLogger(__name__)

STOP_EVENTS = {"bounced", "rejected", "complained"}


# Mark the address undeliverable on every account that uses it and cancel its queued emails.
def mark_undeliverable(email, reason, when=None):
    """Returns how many accounts were marked."""
    email = (email or "").strip()
    if not email:
        return 0
    when = when or timezone.now()
    users = User.objects.filter(Q(email__iexact=email) | Q(email_prefs__custom_email__iexact=email)).distinct()
    marked = 0
    for user in users.iterator():
        prefs, _created = EmailPreferences.objects.get_or_create(user=user)
        marked += EmailPreferences.objects.filter(pk=prefs.pk).filter(
            Q(undeliverable_at__isnull=True) | Q(undeliverable_at__lt=when),
        ).update(undeliverable_email=email, undeliverable_reason=reason[:20], undeliverable_at=when,
                 updated_at=timezone.now())
    EmailOutbox.objects.filter(to_email__iexact=email, status=EmailOutbox.Status.PENDING).update(
        status=EmailOutbox.Status.CANCELLED, last_error=f"address {reason}")
    return marked


# Take a tracking event from anymail; react only to a bounce, rejection or complaint.
@receiver(tracking)
def handle_tracking(sender, event, esp_name, **kwargs):
    if event.event_type not in STOP_EVENTS:
        return
    marked = mark_undeliverable(event.recipient, event.event_type, event.timestamp)
    logger.info("%s webhook: %s for %s account(s)", esp_name, event.event_type, marked)
