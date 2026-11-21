"""Команда prune_insights: видаляє лічильники статистики, старші за 104 тижні (Heroku Scheduler, щодня)."""
from django.core.management.base import BaseCommand

from insights.stats import KEEP_WEEKS, prune


# Прибирає старі тижневі лічильники.
class Command(BaseCommand):
    """Delete weekly insight counters older than 104 weeks. Safe to run any time; daily in production."""
    help = "Delete owner-insight counters older than 104 weeks."

    # Видаляє й друкує кількість.
    def handle(self, *args, **options):
        deleted = prune()
        self.stdout.write(f"Deleted {deleted} insight counters older than {KEEP_WEEKS} weeks.")
