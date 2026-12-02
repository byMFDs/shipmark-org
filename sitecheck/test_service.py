"""The service layer: gating, URL injection, rate limits and scheduled re-checks. No network."""
from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from projects.models import Project
from projects.tests import make_project, make_user

from . import service
from .test_support import ALL_SECRETS, clean_pages, fake_site, leaky_pages, live_project, verify_domain
from .models import SiteCheck
from .scanner.run import scan as real_scan


# Routes every scan of a test through a fake site, and remembers which hosts were scanned and requested.
class use_site:
    """A context manager: scans inside it read `pages` instead of the network."""

    # Build the fake site for these pages.
    def __init__(self, pages):
        self.fetch = fake_site(pages)
        self.scanned = []
        self._patch = patch.object(service, "scan", self._scan)

    # Scan through the fake site and record the host.
    def _scan(self, host, fetch=None):
        self.scanned.append(host)
        return real_scan(host, fetch=self.fetch)

    # Start patching the service.
    def __enter__(self):
        self._patch.start()
        return self

    # Stop patching the service.
    def __exit__(self, *exc):
        self._patch.stop()


# Who may run a check: enforced in the service, whatever the view or template does.
class GateTests(TestCase):
    """Who may run a check: enforced in the service, whatever the view or template does."""

    # Make an owner and a stranger.
    def setUp(self):
        self.owner = make_user("ann")
        self.other = make_user("bob")

    # A published project with a verified domain can be checked by its owner, and only its saved host is scanned.
    def test_owner_of_published_verified_project_can_check(self):
        project = live_project(self.owner)
        with use_site(clean_pages()) as site:
            check = service.run_manual(self.owner, project)
        self.assertEqual((check.status, check.domain, site.scanned), ("done", "example.com", ["example.com"]))

    # A stranger and a signed-out visitor are refused.
    def test_not_the_owner_is_refused(self):
        project = live_project(self.owner)
        with use_site(clean_pages()):
            with self.assertRaises(service.SiteCheckDenied) as stranger:
                service.run_manual(self.other, project)
            from django.contrib.auth.models import AnonymousUser
            with self.assertRaises(service.SiteCheckDenied) as anonymous:
                service.run_manual(AnonymousUser(), project)
        self.assertEqual((stranger.exception.code, anonymous.exception.code), (service.NOT_OWNER, service.ANONYMOUS))
        self.assertEqual(SiteCheck.objects.count(), 0)

    # A draft, hidden or removed project is refused even with a verified domain.
    def test_unpublished_project_is_refused(self):
        for status in (Project.Status.DRAFT, Project.Status.HIDDEN, Project.Status.REMOVED):
            with self.subTest(status=status):
                project = live_project(self.owner, name=f"P {status}", url=f"https://{status}.example.org/",
                                       status=status)
                with use_site(clean_pages()) as site, self.assertRaises(service.SiteCheckDenied) as caught:
                    service.run_manual(self.owner, project)
                self.assertEqual(caught.exception.code, service.UNPUBLISHED)
                self.assertEqual(site.fetch.calls, [])  # nothing was requested

    # A project whose domain is not verified (or has no live address, or an outdated proof) is refused.
    def test_unverified_project_is_refused(self):
        cases = {
            "pending": (live_project(self.owner, "A", "https://a.example.org/", verified=False), service.UNVERIFIED),
            "no url": (make_project(self.owner, name="B"), service.NO_DOMAIN),
            "ip": (make_project(self.owner, name="C", live_url="https://93.184.216.34/"), service.NO_DOMAIN),
        }
        stale = live_project(self.owner, "D", "https://d.example.org/", verified=False)
        verify_domain(stale, days_ago=60)  # confirmed too long ago to count as live
        cases["stale"] = (stale, service.UNVERIFIED)
        for name, (project, state) in cases.items():
            with self.subTest(case=name), use_site(clean_pages()) as site:
                with self.assertRaises(service.SiteCheckDenied) as caught:
                    service.run_manual(self.owner, project)
                self.assertEqual(caught.exception.code, state)
                self.assertEqual(site.fetch.calls, [])

    # Changing the live address after verification means the new address is not verified.
    def test_changed_address_is_not_verified(self):
        project = live_project(self.owner)
        Project.objects.filter(pk=project.pk).update(live_url="https://elsewhere.example.net/")
        project.refresh_from_db()
        self.assertEqual(service.access_for(self.owner, project).state, service.UNVERIFIED)

    # A suspended owner cannot run checks.
    def test_suspended_owner_is_refused(self):
        project = live_project(self.owner)
        User.objects.filter(pk=self.owner.pk).update(is_suspended=True)
        project.owner.refresh_from_db()
        self.assertEqual(service.access_for(project.owner, project).state, service.SUSPENDED)


# Rate limits: 1 manual check per project per 10 minutes, 10 per user per day, scheduled once a day.
class LimitTests(TestCase):
    """Rate limits: 1 manual check per project per 10 minutes, 10 per user per day, scheduled once a day."""

    # Make an owner with a verified project.
    def setUp(self):
        cache.clear()
        self.owner = make_user("ann")
        self.project = live_project(self.owner)
        self.now = timezone.now()

    # A second manual check within 10 minutes is refused, and nothing is requested or stored.
    def test_one_manual_check_per_project_per_ten_minutes(self):
        with use_site(clean_pages()) as site:
            service.run_manual(self.owner, self.project, now=self.now)
            calls = len(site.fetch.calls)
            with self.assertRaises(service.SiteCheckLimited) as caught:
                service.run_manual(self.owner, self.project, now=self.now + timedelta(minutes=9))
            self.assertEqual(caught.exception.kind, "project")
            self.assertEqual(len(site.fetch.calls), calls)
            service.run_manual(self.owner, self.project, now=self.now + timedelta(minutes=10, seconds=1))
        self.assertEqual(SiteCheck.objects.count(), 2)

    # A person can run at most 10 manual checks in 24 hours, across all of their projects.
    def test_ten_manual_checks_per_user_per_day(self):
        projects = [live_project(self.owner, f"P{i}", f"https://site{i}.example.org/") for i in range(11)]
        with use_site(clean_pages()):
            for project in projects[:10]:
                service.run_manual(self.owner, project, now=self.now)
            with self.assertRaises(service.SiteCheckLimited) as caught:
                service.run_manual(self.owner, projects[10], now=self.now + timedelta(hours=1))
            self.assertEqual(caught.exception.kind, "user")
            service.run_manual(self.owner, projects[10], now=self.now + timedelta(hours=24, seconds=1))
        self.assertEqual(SiteCheck.objects.filter(triggered_by=self.owner).count(), 11)

    # Another person's checks do not use up this person's allowance.
    def test_limits_are_per_user(self):
        other = make_user("bob")
        theirs = live_project(other, "Theirs", "https://theirs.example.org/")
        with use_site(clean_pages()):
            service.run_manual(self.owner, self.project, now=self.now)
            service.run_manual(other, theirs, now=self.now)
        self.assertEqual(SiteCheck.objects.count(), 2)

    # A site that cannot be reached still counts as a check, so a broken site cannot be hammered.
    def test_unreachable_attempts_count(self):
        from verification.net import FetchError

        def down(url, **kwargs):
            raise FetchError("connect")

        with patch.object(service, "scan", lambda host, fetch=None: real_scan(host, fetch=down)):
            check = service.run_manual(self.owner, self.project, now=self.now)
            self.assertEqual((check.status, check.error), ("unreachable", "connect"))
            with self.assertRaises(service.SiteCheckLimited):
                service.run_manual(self.owner, self.project, now=self.now + timedelta(minutes=1))

    # The scheduled run needs an earlier check, runs once a day, and stores a result only when it changed.
    def test_scheduled_runs_once_a_day_and_stores_only_changes(self):
        with use_site(clean_pages()):
            self.assertEqual(service.run_scheduled(self.project, now=self.now), service.SKIPPED)  # never checked
            service.run_manual(self.owner, self.project, now=self.now)
            self.assertEqual(service.run_scheduled(self.project, now=self.now + timedelta(hours=23)), service.SKIPPED)
            later = self.now + timedelta(hours=25)
            self.assertEqual(service.run_scheduled(self.project, now=later), service.UNCHANGED)
            self.assertEqual(SiteCheck.objects.count(), 1)
            self.assertEqual(SiteCheck.objects.get().checked_at, later)  # "still the same" is recorded
            self.assertEqual(service.run_scheduled(self.project, now=later + timedelta(hours=1)), service.SKIPPED)
        with use_site(leaky_pages()):
            self.assertEqual(service.run_scheduled(self.project, now=later + timedelta(hours=26)), service.STORED)
        self.assertEqual(SiteCheck.objects.count(), 2)
        self.assertEqual(SiteCheck.objects.first().trigger, "scheduled")

    # The scheduled run refuses a project that is no longer published or verified, with no request at all.
    def test_scheduled_respects_the_gate(self):
        with use_site(clean_pages()) as site:
            service.run_manual(self.owner, self.project, now=self.now)
            calls = len(site.fetch.calls)
            Project.objects.filter(pk=self.project.pk).update(status=Project.Status.DRAFT)
            project = Project.objects.get(pk=self.project.pk)
            self.assertEqual(service.run_scheduled(project, now=self.now + timedelta(days=2)), service.SKIPPED)
            self.assertEqual(len(site.fetch.calls), calls)


# What is stored: masked findings only, never a full secret.
class StorageTests(TestCase):
    """What is stored: masked findings only, never a full secret."""

    # Every JSON column of a stored check is free of the full secrets.
    def test_stored_check_holds_no_full_secret(self):
        owner = make_user("ann")
        project = live_project(owner)
        with use_site(leaky_pages()):
            check = service.run_manual(owner, project)
        check.refresh_from_db()
        self.assertGreaterEqual(check.counts["critical"], 3)
        import json
        stored = json.dumps([check.findings, check.counts, check.notes, check.stack, check.error, check.domain])
        for secret in ALL_SECRETS:
            self.assertNotIn(secret, stored)
        masked = [e for f in check.findings for e in f["evidence"] if "…" in e]
        self.assertTrue(masked)

    # Only the newest 30 checks of a project are kept.
    def test_old_checks_are_pruned(self):
        owner = make_user("ann")
        project = live_project(owner)
        start = timezone.now() - timedelta(days=90)
        SiteCheck.objects.bulk_create([
            SiteCheck(project=project, domain="example.com", status="done", created_at=start + timedelta(hours=i),
                      checked_at=start + timedelta(hours=i))
            for i in range(service.KEEP_CHECKS + 3)
        ])
        with use_site(clean_pages()):
            service.run_manual(owner, project)
        self.assertEqual(SiteCheck.objects.filter(project=project).count(), service.KEEP_CHECKS)
        self.assertEqual(SiteCheck.objects.filter(project=project).first().trigger, "manual")  # the newest stayed
