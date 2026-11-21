"""Check proof, the directory, contact, streaks and the status migration."""
from datetime import UTC, datetime, timedelta
from io import StringIO
from xml.etree import ElementTree

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import SimpleTestCase, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.contact import clean_contact
from accounts.export import build_export
from accounts.models import User
from accounts.shipweek import last_weeks, shipped_weeks, streak, week_start
from moderation.models import AuditLog
from projects.badges import profile_badge
from projects.models import BuildLogEntry, HallmarkRecord, Project, Tag
from projects.tests import make_project, make_user
from verification.models import DomainVerification, RepoLink, UptimeCheck


# Check normalisation and the rejection of addresses with unsafe schemes.
class ContactValidationTests(SimpleTestCase):
    # Accept only full addresses with allowed schemes.
    def test_validate_contact(self):
        self.assertEqual(clean_contact(" MAILTO:me+hire@example.com "), "mailto:me+hire@example.com")
        self.assertEqual(clean_contact("HTTPS://example.com/hello?via=profile"), "https://example.com/hello?via=profile")
        self.assertEqual(clean_contact(""), "")
        for value in ("javascript:blocked", "data:text/plain,blocked", "ftp://example.com", "//example.com",
                      "me@example.com", "mailto:me@example.com?subject=test", "mailto:me%0A@example.com",
                      "https://user@example.com", "https://example.com:99999", "https://[::",
                      "https://example.com\\other", "https://example.com\n", "https://example.com/" + "x" * 200):
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    clean_contact(value)


# Check ISO week boundaries and the streak rules.
class ShipWeekRulesTests(SimpleTestCase):
    # A Sunday minute and a Monday fall into different ISO years.
    def test_utc_week_boundary_and_year(self):
        sunday = datetime(2021, 1, 3, 23, 59, tzinfo=UTC)
        monday = sunday + timedelta(minutes=1)
        self.assertEqual(week_start(sunday).isocalendar()[:2], (2020, 53))
        self.assertEqual(week_start(monday).isocalendar()[:2], (2021, 1))
        weeks = {week_start(sunday), week_start(monday)}
        self.assertEqual(last_weeks(weeks, monday)[-2:], [(53, True), (1, True)])
        self.assertEqual(streak(weeks, monday), 2)

    # The current empty week keeps the streak; a finished one breaks it.
    def test_open_and_skipped_week(self):
        now = datetime(2026, 11, 20, tzinfo=UTC)
        previous = week_start(now - timedelta(weeks=1))
        old = week_start(now - timedelta(weeks=3))
        self.assertEqual(streak({previous, old}, now), 1)
        self.assertEqual(streak({previous, old}, now + timedelta(weeks=1)), 0)


# Check weeks from the database and the cache reset after changes.
class ShipWeekFactsTests(TestCase):
    # Publish a project, add an entry and remove both facts by hiding.
    def test_only_published_projects_and_cache_invalidation(self):
        cache.clear()
        person = make_user("maker")
        now = timezone.now()
        draft = make_project(person, status=Project.Status.DRAFT)
        draft.launched_at = now - timedelta(weeks=1)
        draft.save(update_fields=["launched_at"])
        BuildLogEntry.objects.create(project=draft, text="Draft notes")
        self.assertEqual(shipped_weeks(person.pk), set())
        with self.captureOnCommitCallbacks(execute=True):
            draft.status = Project.Status.PUBLISHED
            draft.save(update_fields=["status"])
        self.assertEqual(shipped_weeks(person.pk), {week_start(draft.launched_at), week_start(now)})
        with self.captureOnCommitCallbacks(execute=True):
            draft.status = Project.Status.HIDDEN
            draft.save(update_fields=["status"])
        self.assertEqual(shipped_weeks(person.pk), set())
        with self.captureOnCommitCallbacks(execute=True):
            draft.status = Project.Status.PUBLISHED
            draft.save(update_fields=["status"])
        shipped_weeks(person.pk)
        with self.captureOnCommitCallbacks(execute=True):
            draft.log_entries.all().delete()
        self.assertEqual(shipped_weeks(person.pk), {week_start(draft.launched_at)})


# Check the stamp life cycle and profile controls.
class BuilderPortfolioTests(TestCase):
    # Set up a public owner and one project.
    @classmethod
    def setUpTestData(cls):
        cls.person = make_user("proof-builder", display_name="River Coast", email="private@example.com",
                               status=User.Status.OPEN_TO_WORK, specialization=User.Specialization.FRONTEND,
                               contact_url="mailto:public@example.com")
        cls.project = make_project(cls.person, repo_full_name="proof-builder/product")
        cls.page = reverse("accounts:profile", args=[cls.person.username])
        cls.contact = reverse("accounts:contact", args=[cls.person.username])

    # Check earning, re-confirmation, loss and the Proof wall.
    def test_hallmark_lifecycle(self):
        at = timezone.now() - timedelta(days=2)
        link = RepoLink.objects.create(project=self.project, repo_full_name=self.project.repo_full_name,
                                       github_repo_id=105, is_owner=True, checked_at=at, earned_at=at)
        row = HallmarkRecord.objects.get(project=self.project, kind="authored")
        self.assertEqual((row.first_earned_at, row.last_confirmed_at, row.lost_at), (at, at, None))
        self.assertContains(self.client.get(self.page + "?tab=proof"), "Last confirmed")
        link.checked_at = at + timedelta(days=1)
        link.save(update_fields=["checked_at"])
        row.refresh_from_db()
        self.assertEqual(row.first_earned_at, at)
        self.assertEqual(row.last_confirmed_at, link.checked_at)
        link.delete()
        row.refresh_from_db()
        self.assertIsNotNone(row.lost_at)
        self.assertNotContains(self.client.get(self.page + "?tab=proof"), 'data-kind="authored"')

    # Check domain facts and the loss of Steady after failed requests.
    def test_domain_and_uptime_update_their_own_records(self):
        self.project.live_url = "https://product.example.com"
        self.project.save(update_fields=["live_url"])
        at = timezone.now() - timedelta(hours=1)
        domain = DomainVerification.objects.create(
            project=self.project, domain="product.example.com", domain_key="product.example.com", token="fixture-proof",
            status=DomainVerification.Status.VERIFIED, verified_at=at, last_confirmed_at=at,
        )
        live = self.project.hallmark_records.get(kind="live")
        self.assertEqual(live.first_earned_at, at)
        UptimeCheck.objects.bulk_create([UptimeCheck(project=self.project, checked_at=at, ok=True) for _ in range(39)])
        check = UptimeCheck.objects.create(project=self.project, checked_at=timezone.now(), ok=True)
        steady = self.project.hallmark_records.get(kind="steady")
        self.assertEqual(steady.last_confirmed_at, check.checked_at)
        domain.last_confirmed_at = timezone.now()
        domain.save(update_fields=["last_confirmed_at"])
        live.refresh_from_db()
        self.assertEqual(live.last_confirmed_at, domain.last_confirmed_at)
        for _ in range(3):
            UptimeCheck.objects.create(project=self.project, checked_at=timezone.now(), ok=False)
        steady.refresh_from_db()
        self.assertIsNotNone(steady.lost_at)
        self.assertContains(self.client.get(self.page + "?tab=proof"), 'data-kind="live"')
        self.assertNotContains(self.client.get(self.page + "?tab=proof"), 'data-kind="steady"')

    # Check that moving the history again gives the same records.
    def test_backfill_uses_audit_dates_and_is_idempotent(self):
        for suffix in ("earned", "removed"):
            AuditLog.objects.create(action=f"hallmark.authored.{suffix}", target_type="projects.project",
                                    target_id=str(self.project.pk))
        for _ in range(2):
            call_command("backfill_hallmarks", stdout=StringIO())
        row = HallmarkRecord.objects.get(project=self.project, kind="authored")
        self.assertIsNotNone(row.lost_at)
        self.assertLessEqual(row.first_earned_at, row.lost_at)
        self.assertEqual(len(build_export(self.person)["projects"][0]["hallmark_history"]), 1)

    # Check the privacy of the contact and of old sign-in data.
    def test_hidden_profile_removes_contact_and_builder_badge(self):
        self.assertContains(self.client.get(self.page), self.contact)
        self.assertNotContains(self.client.get(self.page), self.person.email)
        response = self.client.get(self.contact + "?next=https://wrong.example")
        self.assertEqual(response.headers["Location"], self.person.contact_url)
        self.assertIn("no-store", response.headers["Cache-Control"])
        User.objects.filter(pk=self.person.pk).update(is_suspended=True)
        self.assertEqual(self.client.get(self.page).status_code, 404)
        self.assertEqual(self.client.get(self.contact).status_code, 404)
        badge_url = reverse("projects:badge_profile", args=[self.person.username]) + "?style=builder"
        self.assertContains(self.client.get(badge_url), "not found")

    # Check separate saving, export and access to the badge.
    def test_hiring_settings_and_badge_snippets(self):
        self.assertNotContains(self.client.get(self.page), "Embed badge")
        self.client.force_login(self.person)
        response = self.client.post("/settings/?section=hiring", {
            "display_name": "Ignored", "status": "available_for_freelance",
            "specialization": "backend", "contact_url": "https://example.com/contact",
        })
        self.assertRedirects(response, "/settings/?section=hiring")
        self.person.refresh_from_db()
        profile = build_export(self.person)["profile"]
        self.assertEqual(profile["display_name"], "River Coast")
        self.assertEqual(profile["specialization"], "backend")
        self.assertEqual(profile["contact_url"], "https://example.com/contact")
        self.assertContains(self.client.get("/settings/?section=share"), "?style=builder")
        self.assertNotContains(self.client.get(self.page), "Embed badge")
        self.client.force_login(make_user("other-builder"))
        self.client.post("/settings/?section=hiring", {"contact_url": "https://other.example", "user": self.person.pk})
        self.person.refresh_from_db()
        self.assertEqual(self.person.contact_url, "https://example.com/contact")

    # Check the SVG as XML, its headers and the escaping of values.
    def test_builder_svg_escapes_username_and_omits_display_name(self):
        malicious_name = 'A <marker> & "quoted"'
        User.objects.filter(pk=self.person.pk).update(display_name=malicious_name)
        url = reverse("projects:badge_profile", args=[self.person.username]) + "?style=builder"
        response = self.client.get(url)
        root = ElementTree.fromstring(response.content)
        self.assertNotIn(malicious_name, root.attrib["aria-label"])
        self.assertIn("0 verified", root.attrib["aria-label"])
        self.assertEqual(response.headers["Content-Type"], "image/svg+xml; charset=utf-8")
        self.assertIn("max-age=3600", response.headers["Cache-Control"])
        self.assertIn("sandbox", response.headers["Content-Security-Policy"])
        localized = self.client.get(url + "&lang=uk")
        self.assertContains(localized, "Перевірено 0")
        self.assertEqual(localized.headers["Content-Language"], "uk")
        self.assertNotIn("Cookie", localized.headers.get("Vary", ""))
        svg = profile_badge(malicious_name, 0, builder=(0, 0))
        root = ElementTree.fromstring(svg)
        self.assertIn(malicious_name, root.attrib["aria-label"])
        self.assertNotIn("<marker>", svg)

    # Check combined filters, proof priority and newest first.
    def test_catalog_filters_and_sort(self):
        self.person.skills.add(Tag.objects.create(name="Python", slug="python"))
        latest = make_user("latest", status=User.Status.NOT_AVAILABLE, specialization=User.Specialization.FRONTEND)
        make_user("unlisted")
        freelance = make_user("independent", status=User.Status.AVAILABLE_FOR_FREELANCE)
        RepoLink.objects.create(project=self.project, repo_full_name=self.project.repo_full_name,
                                github_repo_id=105, is_owner=True, checked_at=timezone.now())
        User.objects.filter(pk=latest.pk).update(date_joined=timezone.now() + timedelta(seconds=5))
        for params, expected in (
            ({}, [self.person, freelance, latest]),
            ({"sort": "newest"}, [latest, freelance, self.person]),
            ({"hire": "1", "verified": "1", "specialization": "frontend", "skill": "python",
              "status": "open_to_work"}, [self.person]),
            ({"q": "River Coast"}, [self.person]),
            ({"skill": "rust"}, []),
        ):
            with self.subTest(params=params):
                self.assertEqual(self.client.get("/builders/", params).context["results"], expected)

    # Check clearing the address with an audit entry and reading the history in Users.
    def test_staff_contact_action(self):
        admin = User.objects.create_superuser("root-admin", password="test")
        self.client.force_login(admin)
        url = reverse("admin:accounts_user_changelist")
        self.assertContains(self.client.get(url), "Weeks shipping")
        self.assertContains(self.client.get(reverse("admin:accounts_user_change", args=[self.person.pk])), "Hallmark history")
        self.client.post(url, {"action": "clear_contact", "_selected_action": self.person.pk, "index": 0})
        self.person.refresh_from_db()
        self.assertEqual(self.person.contact_url, "")
        self.assertTrue(AuditLog.objects.filter(action="moderation.user.contact_cleared", actor=admin).exists())


# Check moving old records with the real migration.
class HiringMigrationTests(TransactionTestCase):
    # Move all old statuses and restore unambiguous values.
    def test_status_forward_and_safe_reverse(self):
        old_target = [("accounts", "0008_user_is_system_account")]
        new_target = [("accounts", "0009_hiring_profile")]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(old_target)
            old_users = executor.loader.project_state(old_target).apps.get_model("accounts", "User")
            old = ["open_to_work", "open_to_collaborate", "building_in_public", "hiring", ""]
            for index, status in enumerate(old):
                old_users.objects.create(username=f"migration-{index}", status=status)
            MigrationExecutor(connection).migrate(new_target)
            self.assertEqual(list(User.objects.filter(username__startswith="migration-").order_by("username")
                                  .values_list("status", flat=True)),
                             ["open_to_work", "available_for_freelance", "building_own_products", "", ""])
            MigrationExecutor(connection).migrate(old_target)
            self.assertEqual(list(old_users.objects.filter(username__startswith="migration-").order_by("username")
                                  .values_list("status", flat=True)), old[:3] + ["", ""])
        finally:
            MigrationExecutor(connection).migrate(executor.loader.graph.leaf_nodes())
