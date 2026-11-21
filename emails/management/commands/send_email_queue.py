"""The send_email_queue command: sends queued emails with retries and removes old records (every 10 minutes)."""
from django.core.management.base import BaseCommand

from emails.sending import prune, send_due


# Send the emails whose time has come.
class Command(BaseCommand):
    """Send due emails from EmailOutbox. Safe to run often: claimed rows are never sent twice."""
    help = "Send queued emails (retries failures with a growing delay)."

    # How many emails per run.
    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=200)

    # Send and print a summary.
    def handle(self, *args, **options):
        counts = send_due(limit=max(1, options["limit"]))
        pruned = prune()
        self.stdout.write(f"Sent {counts['sent']}, retry later {counts['retry']}, failed {counts['failed']}, "
                          f"cancelled {counts['cancelled']}. Deleted {pruned} old email records.")
