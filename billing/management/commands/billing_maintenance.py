"""Завершує прострочене Pro та звіряє пропущені оновлення з платіжним провайдером."""
from django.core.management.base import BaseCommand, CommandError

from billing.flags import enabled
from billing.services import maintenance


# Команда для щоденного запуску в Scheduler.
class Command(BaseCommand):
    help = "Expire billing access and reconcile overdue subscriptions."

    # Запускає звірку і повідомляє про недоступні для перевірки підписки.
    def handle(self, *args, **options):
        if not enabled():
            self.stdout.write("Billing is disabled.")
            return
        counts = maintenance()
        self.stdout.write(" ".join(f"{key}={value}" for key, value in counts.items()))
        if counts["errors"]:
            raise CommandError("Some provider subscriptions could not be reconciled.")
