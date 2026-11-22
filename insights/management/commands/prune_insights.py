"""The prune_insights command: deletes insight counters older than 104 weeks (Heroku Scheduler, daily)."""
from django.core.management.base import BaseCommand

from insights.stats import KEEP_WEEKS, prune


# Remove old weekly counters.
class Command(BaseCommand):
    """Delete weekly insight counters older than 104 weeks. Safe to run any time; daily in production."""
    help = "Delete owner-insight counters older than 104 weeks."

    # Delete and print the count.
    def handle(self, *args, **options):
        deleted = prune()
        self.stdout.write(f"Deleted {deleted} insight counters older than {KEEP_WEEKS} weeks.")
