"""Додає підтверджені тестові ціни для локального fake без мережі й секретів."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from billing import flags, pricing
from billing.models import Plan


# Створює тариф локальної симуляції, якщо його ще немає.
class Command(BaseCommand):
    help = "Create the local fake Pro offer; existing plan amounts are kept."

    # Зчитує необов'язкові суми тестового тарифу в мінімальних одиницях валюти.
    def add_arguments(self, parser):
        parser.add_argument("--month", type=int, default=900)
        parser.add_argument("--year", type=int, default=9000)

    # Заповнює лише тестову базу SQLite у режимі DEBUG із fake.
    def handle(self, *args, **options):
        if not (flags.enabled() and flags.provider_name() == "fake"
                and settings.DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3"):
            raise CommandError("Use DEBUG, the fake provider and a local SQLite database.")
        if min(options["month"], options["year"]) <= 0:
            raise CommandError("Prices must be positive.")
        plan, _ = Plan.objects.get_or_create(code="pro", defaults={
            "currency": settings.BILLING_CURRENCY, "monthly_amount": options["month"], "yearly_amount": options["year"],
        })
        pricing.sync_plan(plan)
        self.stdout.write("Fake prices ready. Open /pricing/.")
