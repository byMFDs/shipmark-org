"""The run_site_checks command: the daily re-check of published projects whose owner has run a site check.

    python manage.py run_site_checks

Run it once a day (Heroku Scheduler, see docs/SITE_CHECKS.md). It does nothing while SITE_CHECKS_ENABLED is off, so
the job can be added before the flag is switched on. Each project is checked at most once per 24 hours, only while it
is published with a verified domain, and a result is stored only when its findings changed. An error on one site is
logged and the run goes on.
"""
import logging

from django.core.management.base import BaseCommand

from sitecheck import flags, service

logger = logging.getLogger(__name__)
DEFAULT_LIMIT = 200


# The command object Django runs.
class Command(BaseCommand):
    help = "Re-check published projects with a verified domain (once a day each); store only changed results."

    # The cap on projects per run keeps one run short.
    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="Most projects to check in this run.")

    # Check every due project, then print one summary line.
    def handle(self, *args, **options):
        if not flags.enabled():
            self.stdout.write("Site checks are switched off (SITE_CHECKS_ENABLED). Nothing to do.")
            return
        counts = {service.SKIPPED: 0, service.UNCHANGED: 0, service.STORED: 0, "errors": 0}
        seen = 0
        for project in service.scheduled_candidates().order_by("pk"):
            if seen >= max(1, options["limit"]):
                break
            try:
                outcome = service.run_scheduled(project)
            except Exception:  # one broken site or bug must never stop the run
                logger.exception("Scheduled site check failed for project %s", project.pk)
                counts["errors"] += 1
                continue
            counts[outcome] += 1
            if outcome != service.SKIPPED:
                seen += 1
        self.stdout.write(
            f"Stored {counts[service.STORED]}, unchanged {counts[service.UNCHANGED]}, "
            f"skipped {counts[service.SKIPPED]}, errors {counts['errors']}."
        )
