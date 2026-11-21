"""Check visible launches and updates at the ISO week boundary."""
from datetime import UTC, datetime, timedelta

from django.contrib.auth.models import AnonymousUser
from django.test import TestCase

from projects.models import BuildLogEntry, Project
from projects.tests import make_project, make_user

from .shipweek import shipped_this_week


# Pick projects by UTC events and hide private ones.
class ShippedProjectsTests(TestCase):
    # Check year boundaries, duplicates and visibility with one set of facts.
    def test_week_boundaries_deduplication_and_visibility(self):
        start = datetime(2025, 12, 29, tzinfo=UTC)
        before = start - timedelta(seconds=1)
        end = start + timedelta(weeks=1)
        owner = make_user("builder")
        launch = make_project(owner, "Launch")
        updated = make_project(owner, "Updated")
        old = make_project(owner, "Old")
        future = make_project(owner, "Future")
        draft = make_project(owner, "Draft", status=Project.Status.DRAFT)
        hidden = make_project(owner, "Hidden", status=Project.Status.HIDDEN)
        for project, launched_at in ((launch, start), (updated, before), (old, before), (future, end),
                                     (draft, start), (hidden, start)):
            Project.objects.filter(pk=project.pk).update(launched_at=launched_at)
        for project, time in ((launch, start), (launch, start), (updated, end - timedelta(seconds=1)),
                              (old, before), (future, end), (draft, start), (hidden, start)):
            entry = BuildLogEntry.objects.create(project=project, text="Update")
            BuildLogEntry.objects.filter(pk=entry.pk).update(created_at=time)
        week, rows = shipped_this_week(AnonymousUser(), start + timedelta(days=6))
        self.assertEqual(week, 1)
        self.assertEqual([(p.pk, p.week_launched) for p in rows], [(updated.pk, False), (launch.pk, True)])
