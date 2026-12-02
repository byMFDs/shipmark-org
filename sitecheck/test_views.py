"""The pages: gating over HTTP, URL injection, the flag, the project section and the report."""
from datetime import timedelta
from io import StringIO

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import resolve, reverse
from django.utils import timezone

from projects.models import Project
from projects.tests import make_project, make_user

from . import service, urls
from .models import SiteCheck
from .test_support import ALL_SECRETS, OPENAI_KEY, clean_pages, leaky_pages, live_project, use_site, verify_domain


# Address helpers for a project.
def run_url(project):
    return reverse("sitecheck:run", args=[project.owner.username, project.slug])


# The report address of a project.
def report_url(project):
    return reverse("sitecheck:report", args=[project.owner.username, project.slug])


# Shared data: an owner, a stranger and a published project with a verified domain.
@override_settings(SITE_CHECKS_ENABLED=True)
class ViewTestCase(TestCase):
    """Shared data: an owner, a stranger and a published project with a verified domain."""

    # Start every test with empty caches and the standard users.
    def setUp(self):
        cache.clear()
        self.owner = make_user("ann")
        self.other = make_user("bob")
        self.project = live_project(self.owner)


# Who can reach what.
class GatingTests(ViewTestCase):
    """Who can reach what."""

    # Signed-out visitors are sent to sign in, and nothing is created.
    def test_anonymous_is_redirected(self):
        with use_site(clean_pages()) as site:
            for response in (self.client.post(run_url(self.project)), self.client.get(report_url(self.project))):
                self.assertEqual(response.status_code, 302)
                self.assertIn("login", response["Location"])
        self.assertEqual((SiteCheck.objects.count(), site.fetch.calls), (0, []))

    # Another signed-in person gets the same 404 as for a project that does not exist.
    def test_non_owner_gets_404(self):
        self.client.force_login(self.other)
        with use_site(clean_pages()) as site:
            self.assertEqual(self.client.post(run_url(self.project)).status_code, 404)
            self.assertEqual(self.client.get(report_url(self.project)).status_code, 404)
        self.assertEqual((SiteCheck.objects.count(), site.fetch.calls), (0, []))

    # Not even staff can open another person's report.
    def test_staff_gets_404_too(self):
        staff = make_user("root", is_staff=True, is_superuser=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(report_url(self.project)).status_code, 404)

    # The owner of a draft sees the locked state and nothing is run.
    def test_unpublished_project_is_locked(self):
        project = live_project(self.owner, "Draft", "https://draft.example.org/", status=Project.Status.DRAFT)
        self.client.force_login(self.owner)
        with use_site(clean_pages()) as site:
            response = self.client.post(run_url(project), follow=True)
        self.assertContains(response, "Publish this project first.")
        self.assertEqual((SiteCheck.objects.count(), site.fetch.calls), (0, []))
        page = self.client.get(project.get_absolute_url())
        self.assertContains(page, "Publish this project first.")
        self.assertNotContains(page, "Run site check")

    # The owner of a project without verification sees the locked state with a link to the verification step.
    def test_unverified_project_is_locked_with_a_link(self):
        project = live_project(self.owner, "Raw", "https://raw.example.org/", verified=False)
        self.client.force_login(self.owner)
        page = self.client.get(project.get_absolute_url())
        self.assertContains(page, "Verify your domain first.")
        edit = reverse("projects:edit", args=[self.owner.username, project.slug])
        self.assertContains(page, f'href="{edit}#domain-title"')
        self.assertNotContains(page, run_url(project))
        with use_site(clean_pages()) as site:
            self.client.post(run_url(project))
        self.assertEqual((SiteCheck.objects.count(), site.fetch.calls), (0, []))

    # A project without a live address says so and links to the field.
    def test_project_without_live_address_is_locked(self):
        project = make_project(self.owner, name="Bare")
        self.client.force_login(self.owner)
        page = self.client.get(project.get_absolute_url())
        self.assertContains(page, "Add your live address first.")

    # The owner of a published, verified project can run a check and read the report.
    def test_owner_can_run_and_read_the_report(self):
        self.client.force_login(self.owner)
        page = self.client.get(self.project.get_absolute_url())
        self.assertContains(page, "Run site check")
        self.assertContains(page, "Looks at your live homepage")
        with use_site(leaky_pages()):
            response = self.client.post(run_url(self.project), follow=True)
        self.assertContains(response, "Site check finished.")
        self.assertContains(response, "3 Critical")
        self.assertContains(response, "View full report")
        report = self.client.get(report_url(self.project))
        self.assertEqual(report.status_code, 200)
        self.assertContains(report, "OpenAI API key in public code")
        self.assertContains(report, "Copy fix prompt")
        self.assertContains(report, "Fix prompt")
        self.assertContains(report, f"{OPENAI_KEY[:4]}…{OPENAI_KEY[-4:]}")
        self.assertContains(report, "Anyone who opens your site can copy this key")

    # The report is never indexed.
    def test_report_is_noindex(self):
        self.client.force_login(self.owner)
        with use_site(clean_pages()):
            self.client.post(run_url(self.project))
        response = self.client.get(report_url(self.project))
        self.assertIn("noindex", response["X-Robots-Tag"])
        self.assertContains(response, '<meta name="robots" content="noindex, nofollow">')
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertContains(response, "No problems found.")

    # The report is readable before any check, and shows how to start.
    def test_report_before_any_check(self):
        self.client.force_login(self.owner)
        response = self.client.get(report_url(self.project))
        self.assertContains(response, "has not been checked yet")

    # Nothing shown anywhere contains a full secret.
    def test_pages_never_show_a_full_secret(self):
        self.client.force_login(self.owner)
        with use_site(leaky_pages()):
            self.client.post(run_url(self.project))
        for page in (self.client.get(report_url(self.project)), self.client.get(self.project.get_absolute_url())):
            for secret in ALL_SECRETS:
                self.assertNotContains(page, secret)

    # An unreachable site is explained in plain words.
    def test_unreachable_site_is_explained(self):
        from verification.net import FetchError
        from unittest.mock import patch

        from .scanner.run import scan as real_scan

        # A fetch that never connects.
        def down(url, **kwargs):
            raise FetchError("timeout")

        self.client.force_login(self.owner)
        with patch.object(service, "scan", lambda host, fetch=None: real_scan(host, fetch=down)):
            response = self.client.post(run_url(self.project), follow=True)
        self.assertContains(response, "The site did not answer in time.")
        self.assertContains(self.client.get(report_url(self.project)), "The site did not answer in time.")

    # GET on the run address is not allowed: a check is never started by a link or a prefetch.
    def test_run_needs_post(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(run_url(self.project)).status_code, 405)

    # Rate limits show a plain message, and the button is disabled with the wait.
    def test_rate_limit_message_and_disabled_button(self):
        self.client.force_login(self.owner)
        with use_site(clean_pages()) as site:
            self.client.post(run_url(self.project))
            calls = len(site.fetch.calls)
            response = self.client.post(run_url(self.project), follow=True)
            self.assertContains(response, "You can run the next check in")
            self.assertContains(response, "disabled")
            self.assertEqual(len(site.fetch.calls), calls)
        self.assertEqual(SiteCheck.objects.count(), 1)

    # The daily limit shows its own message.
    def test_daily_limit_message(self):
        self.client.force_login(self.owner)
        now = timezone.now()
        SiteCheck.objects.bulk_create([
            SiteCheck(project=self.project, triggered_by=self.owner, domain="example.com", status="done",
                      created_at=now - timedelta(minutes=30 + i), checked_at=now) for i in range(10)])
        with use_site(clean_pages()) as site:
            other = live_project(self.owner, "Other", "https://other.example.org/")
            response = self.client.post(run_url(other), follow=True)
        self.assertContains(response, "You have used all 10 site checks for today.")
        self.assertEqual(site.fetch.calls, [])


# No request can choose what is scanned.
class InjectionTests(ViewTestCase):
    """No request can choose what is scanned."""

    # No route takes a URL, domain or host: the only parameters are the owner's username and the project slug.
    def test_routes_take_only_username_and_slug(self):
        for pattern in urls.urlpatterns:
            self.assertEqual(set(pattern.pattern.regex.groupindex), {"username", "slug"})

    # A domain smuggled into the body, the query string or a header is ignored: only the saved domain is scanned.
    def test_other_domains_in_the_request_are_ignored(self):
        self.client.force_login(self.owner)
        evil = {"domain": "evil.example", "url": "https://evil.example/", "host": "evil.example",
                "live_url": "https://evil.example/", "target": "evil.example", "next": "https://evil.example/"}
        with use_site(clean_pages()) as site:
            response = self.client.post(run_url(self.project) + "?domain=evil.example&url=https://evil.example",
                                        data=evil, HTTP_HOST="testserver", HTTP_X_FORWARDED_HOST="evil.example",
                                        HTTP_REFERER="https://evil.example/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(self.project.get_absolute_url()))
        self.assertEqual(site.scanned, ["example.com"])
        self.assertEqual({call["url"].split("/")[2] for call in site.fetch.calls}, {"example.com"})
        self.assertEqual(SiteCheck.objects.get().domain, "example.com")

    # A path that tries to name another host does not resolve to a site check route.
    def test_paths_with_hosts_do_not_resolve(self):
        for path in ("/u/ann/tallyhook/site-check/https://evil.example/", "/site-check/evil.example/",
                     "/u/ann/tallyhook/site-check/run/evil.example/"):
            with self.subTest(path=path):
                try:
                    match = resolve(path)
                except Exception:  # no such route: exactly what is wanted
                    continue
                self.assertNotEqual(match.app_name, "sitecheck")

    # Editing the live address to an unverified domain locks checks again; the old verification does not carry over.
    def test_new_address_needs_new_verification(self):
        self.client.force_login(self.owner)
        Project.objects.filter(pk=self.project.pk).update(live_url="https://internal.example.net/")
        with use_site(clean_pages()) as site:
            self.client.post(run_url(self.project))
        self.assertEqual((SiteCheck.objects.count(), site.fetch.calls), (0, []))


# The feature flag.
class FlagTests(TestCase):
    """The feature flag."""

    # Make an owner with a project that has a stored check.
    def setUp(self):
        self.owner = make_user("ann")
        self.project = live_project(self.owner)
        SiteCheck.objects.create(project=self.project, triggered_by=self.owner, domain="example.com", status="done")

    # The flag is off by default.
    def test_default_is_off(self):
        from django.conf import settings
        self.assertFalse(settings.SITE_CHECKS_ENABLED)

    # While off, every route answers 404 for everyone, signed in or not.
    def test_every_url_is_404_while_off(self):
        for who in (None, self.owner, make_user("bob")):
            if who:
                self.client.force_login(who)
            with self.subTest(user=who):
                self.assertEqual(self.client.get(report_url(self.project)).status_code, 404)
                self.assertEqual(self.client.post(run_url(self.project)).status_code, 404)

    # While off, the project page has no site check section for the owner.
    def test_section_is_hidden_while_off(self):
        self.client.force_login(self.owner)
        page = self.client.get(self.project.get_absolute_url())
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'id="site-check"')
        self.assertNotContains(page, "Site check")
        self.assertIsNone(page.context["site_check"])

    # While on, the owner sees the section and visitors do not.
    @override_settings(SITE_CHECKS_ENABLED=True)
    def test_section_shows_for_the_owner_only_when_on(self):
        self.assertNotContains(self.client.get(self.project.get_absolute_url()), 'id="site-check"')
        self.client.force_login(make_user("bob"))
        self.assertNotContains(self.client.get(self.project.get_absolute_url()), 'id="site-check"')
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.project.get_absolute_url()), 'id="site-check"')

    # While off, the command does nothing.
    def test_command_does_nothing_while_off(self):
        out = StringIO()
        with use_site(clean_pages()) as site:
            call_command("run_site_checks", stdout=out)
        self.assertIn("switched off", out.getvalue())
        self.assertEqual(site.fetch.calls, [])


# The daily command.
@override_settings(SITE_CHECKS_ENABLED=True)
class CommandTests(TestCase):
    """The daily command."""

    # Make an owner with a project that was checked once, 2 days ago.
    def setUp(self):
        cache.clear()
        self.owner = make_user("ann")
        self.project = live_project(self.owner)
        self.long_ago = timezone.now() - timedelta(days=2)
        with use_site(clean_pages()):
            service.run_manual(self.owner, self.project, now=self.long_ago)

    # Run the command and return its summary line.
    def run_command(self, pages):
        out = StringIO()
        with use_site(pages) as site:
            call_command("run_site_checks", stdout=out)
        return out.getvalue().strip(), site

    # An unchanged site stores nothing; a changed one stores a new check.
    def test_stores_only_when_findings_change(self):
        summary, _site = self.run_command(clean_pages())
        self.assertEqual(summary, "Stored 0, unchanged 1, skipped 0, errors 0.")
        self.assertEqual(SiteCheck.objects.count(), 1)
        SiteCheck.objects.update(checked_at=self.long_ago)
        summary, _site = self.run_command(leaky_pages())
        self.assertEqual(summary, "Stored 1, unchanged 0, skipped 0, errors 0.")
        self.assertEqual(SiteCheck.objects.count(), 2)

    # A second run the same day checks nothing.
    def test_once_a_day(self):
        self.run_command(clean_pages())
        summary, site = self.run_command(clean_pages())
        self.assertEqual(summary, "Stored 0, unchanged 0, skipped 1, errors 0.")
        self.assertEqual(site.fetch.calls, [])

    # Projects nobody ever checked, drafts and unverified projects are not scanned.
    def test_never_scans_unasked_unpublished_or_unverified(self):
        live_project(self.owner, "Never", "https://never.example.org/")  # no check run: nothing is scanned
        Project.objects.filter(pk=self.project.pk).update(status=Project.Status.DRAFT)
        summary, site = self.run_command(clean_pages())
        self.assertEqual(site.fetch.calls, [])
        self.assertEqual(SiteCheck.objects.count(), 1)
