"""Команда send_email_queue: надсилає листи з черги з повторними спробами й прибирає старі записи (кожні 10 хвилин)."""
from django.core.management.base import BaseCommand

from emails.sending import prune, send_due


# Надсилає листи, яким настав час.
class Command(BaseCommand):
    """Send due emails from EmailOutbox. Safe to run often: claimed rows are never sent twice."""
    help = "Send queued emails (retries failures with a growing delay)."

    # Скільки листів за один запуск.
    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=200)

    # Надсилає й друкує підсумок.
    def handle(self, *args, **options):
        counts = send_due(limit=max(1, options["limit"]))
        pruned = prune()
        self.stdout.write(f"Sent {counts['sent']}, retry later {counts['retry']}, failed {counts['failed']}, "
                          f"cancelled {counts['cancelled']}. Deleted {pruned} old email records.")
