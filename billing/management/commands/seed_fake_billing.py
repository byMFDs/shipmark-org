"""Add confirmed demo prices for the local fake payment provider, without network calls or secrets."""
from django.conf import settings
from django.core import exceptions
from django.core.management.base import BaseCommand, CommandError

from billing import flags, pricing
from billing.admin import PriceField
from billing.models import Plan


# Turn a typed price such as "9.99" into the smallest currency unit (999 cents), exactly like the admin form.
def minor_amount(text, currency):
    try:
        return pricing.to_minor(PriceField.parse(text), currency)
    except exceptions.ValidationError as error:
        raise CommandError(f"{text}: {' '.join(error.messages)}") from error
    except ValueError as error:
        raise CommandError(f"{text}: this price does not fit the currency {currency.upper()}.") from error


# Create the local simulation plan when it does not exist yet.
class Command(BaseCommand):
    help = "Create the local fake Pro offer (prices like 9.99); existing plan amounts are kept."

    # Read optional demo prices in the normal form people type: 9.99 or 9,99.
    def add_arguments(self, parser):
        parser.add_argument("--month", default="9.99", help="Monthly price, for example 9.99")
        parser.add_argument("--year", default="99.90", help="Yearly price, for example 99.90")

    # Fill only a local SQLite database while DEBUG billing uses the fake provider.
    def handle(self, *args, **options):
        if not (flags.enabled() and flags.provider_name() == "fake"
                and settings.DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3"):
            raise CommandError("Use DEBUG, the fake provider and a local SQLite database.")
        currency = settings.BILLING_CURRENCY
        month, year = minor_amount(options["month"], currency), minor_amount(options["year"], currency)
        plan, _ = Plan.objects.get_or_create(code="pro", defaults={
            "currency": currency, "monthly_amount": month, "yearly_amount": year,
        })
        pricing.sync_plan(plan)
        self.stdout.write("Fake prices ready. Open /pricing/.")
