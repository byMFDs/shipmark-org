"""Заповнює історію штампів з поточних перевірок і журналу."""
from django.core.management.base import BaseCommand

from projects.hallmark_history import record_hallmarks
from projects.models import Project
from projects.proof import HALLMARK_KINDS


# Надає повторювану команду для перенесення даних.
class Command(BaseCommand):
    help = "Backfill hallmark history from saved checks and audit events."

    # Проходить усі проєкти пакетно за первинним ключем.
    def handle(self, *args, **options):
        ids = Project.objects.order_by("pk").values_list("pk", flat=True).iterator(chunk_size=200)
        count = 0
        for project_id in ids:
            record_hallmarks(project_id, HALLMARK_KINDS, backfill=True)
            count += 1
        self.stdout.write(f"Processed {count} projects.")
