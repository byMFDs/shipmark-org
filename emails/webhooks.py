"""Accept only authenticated delivery events from the configured mail provider."""
import base64
import binascii
import hmac
import time

from anymail.exceptions import AnymailWebhookValidationFailure
from anymail.webhooks.brevo import BrevoTrackingWebhookView
from anymail.webhooks.postmark import PostmarkTrackingWebhookView
from anymail.webhooks.resend import ResendTrackingWebhookView
from anymail.webhooks.sendgrid import SendGridTrackingWebhookView
from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.http import Http404, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

MAX_BYTES = 256 * 1024
SIGNED_WINDOW = 300
TRACKING = {
    "brevo": BrevoTrackingWebhookView.as_view(),
    "postmark": PostmarkTrackingWebhookView.as_view(),
    "resend": ResendTrackingWebhookView.as_view(),
    "sendgrid": SendGridTrackingWebhookView.as_view(),
}


# Check the Resend (Svix) signature on the raw body and the sending time.
def resend_signed(body, headers, secret):
    if not secret.startswith("whsec_"):
        return False
    try:
        key = base64.b64decode(secret[6:], validate=True)
        message_id = headers["svix-id"]
        timestamp = headers["svix-timestamp"]
        if not key or not message_id or abs(time.time() - int(timestamp)) > SIGNED_WINDOW:
            return False
        signed = f"{message_id}.{timestamp}.".encode("ascii") + body
        expected = base64.b64encode(hmac.digest(key, signed, "sha256"))
        signatures = headers["svix-signature"].encode("ascii").split()
    except (binascii.Error, KeyError, ValueError, OverflowError):
        return False
    return any(signature.startswith(b"v1,") and hmac.compare_digest(signature[3:], expected)
               for signature in signatures)


# Limit the size and pass the event to Anymail, which checks the configured credentials before parsing.
@csrf_exempt
@require_POST
def tracking(request, provider):
    handler = TRACKING.get(provider)
    if not handler or not settings.ANYMAIL_WEBHOOK_SECRET:
        raise Http404
    if settings.EMAIL_PROVIDER and provider != settings.EMAIL_PROVIDER:
        raise Http404
    if provider == "resend" and not settings.RESEND_WEBHOOK_SIGNING_SECRET:
        raise Http404
    if provider == "sendgrid" and not settings.ANYMAIL.get("SENDGRID_TRACKING_WEBHOOK_VERIFICATION_KEY"):
        raise Http404
    try:
        length = int(request.META.get("CONTENT_LENGTH") or 0)
        if length < 0:
            return HttpResponse(status=400)
        if length > MAX_BYTES or len(request.body) > MAX_BYTES:
            return HttpResponse(status=413)
        if provider == "resend" and not resend_signed(request.body, request.headers, settings.RESEND_WEBHOOK_SIGNING_SECRET):
            return HttpResponse(status=400)
        return handler(request)
    except RequestDataTooBig:
        return HttpResponse(status=413)
    except (AnymailWebhookValidationFailure, KeyError, TypeError, ValueError):
        return HttpResponse(status=400)
