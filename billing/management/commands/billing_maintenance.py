"""End expired Pro and reconcile missed updates with the payment provider."""
from django.core.management.base import BaseCommand, CommandError

from billing.flags import enabled
from billing.services import maintenance


# Command for the daily Scheduler run.
class Command(BaseCommand):
    help = "Expire billing access and reconcile overdue subscriptions."

    # Run the reconciliation and report subscriptions that could not be checked.
    def handle(self, *args, **options):
        if not enabled():
            self.stdout.write("Billing is disabled.")
            return
        counts = maintenance()
        self.stdout.write(" ".join(f"{key}={value}" for key, value in counts.items()))
        if counts["errors"]:
            raise CommandError("Some provider subscriptions could not be reconciled.")
