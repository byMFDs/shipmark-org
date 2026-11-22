"""Webhook handling: signature → BillingEvent log (idempotency) → life cycle; an error → 500 so the provider retries.

Order of checks (nothing is parsed or stored before the signature is valid):
1. The provider's signature and timestamp (`provider.parse_webhook`), else InvalidSignature (the view answers 400).
2. One BillingEvent row per (provider, event id), locked for the update: a repeated delivery of a finished event does
   nothing; a failed one is tried again.
3. The lifecycle (`services.apply_event`) inside a savepoint: on an error it is rolled back, the event is marked
   failed with the error's class name only, and ProcessingError tells the view to answer 500, so the provider retries.
"""
import logging

from django.db import transaction
from django.utils import timezone

from .models import BillingEvent
from .providers import get_provider
from .providers.base import InvalidSignature
from . import services

logger = logging.getLogger(__name__)


# The event could not be applied (the provider should send it again).
class ProcessingError(Exception):
    pass


# Take a provider webhook body: check the signature, process each event; return the list of results.
def receive(provider_name, body, headers):
    provider = get_provider(provider_name)
    try:
        events = provider.parse_webhook(body, headers)  # verifies the signature before interpreting the event
    except (AttributeError, KeyError, OverflowError, TypeError, ValueError) as error:
        raise InvalidSignature("invalid event body") from error
    return [process(provider_name, event) for event in events]


# Process one event exactly once.
def process(provider_name, event):
    if not event.id or len(event.id) > 100 or event.occurred_at is None:
        raise InvalidSignature("event without a valid id or timestamp")
    failed = None
    with transaction.atomic():
        BillingEvent.objects.get_or_create(
            provider=provider_name, event_id=event.id,
            defaults={"event_type": event.type[:60], "occurred_at": event.occurred_at},
        )
        record = BillingEvent.objects.select_for_update().get(provider=provider_name, event_id=event.id)
        if record.status in BillingEvent.DONE:
            return "duplicate"
        record.attempts += 1
        try:
            with transaction.atomic():
                outcome, sub = services.apply_event(provider_name, event)
        except Exception as error:  # noqa: BLE001 - any failure: roll back, log the class, let the provider retry
            record.status = BillingEvent.Status.FAILED
            record.error = type(error).__name__[:200]
            failed = error
        else:
            record.status = outcome
            record.subscription = sub
            record.error = ""
            record.processed_at = timezone.now()
        record.save()
    if failed is not None:
        logger.error("billing event %s %s failed: %s", provider_name, record.event_type, type(failed).__name__)
        raise ProcessingError(type(failed).__name__) from failed
    return record.status
