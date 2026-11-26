"""Owner insights tests: who counts, deduplication, atomicity, privacy, redirects, the page, widgets."""
import logging
from datetime import date, datetime, timedelta, UTC
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.db import IntegrityError
from django.db.models import QuerySet
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from projects.models import Project
from projects.tests import make_project, make_user

from . import stats
from .models import InsightCounter
from .track import add, week_start

Kind = InsightCounter.Kind
BROWSER = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
IP = "203.0.113.77"


# Helper: a "person with a browser" client with an address.
def visitor(ua=BROWSER, ip=IP, **extra):
    client = Client(HTTP_USER_AGENT=ua, REMOTE_ADDR=ip, **extra)
    return client


# Sum of the counters of one kind.
def total(kind, **filters):
    return sum(InsightCounter.objects.filter(kind=kind, **filters).values_list("count", flat=True))


# Who counts: people do.
class CountingRulesTests(TestCase):
    """Who counts: people do; the owner, staff, bots, HEAD and prefetch do not; one person once a day."""

    # Prepare people and objects for this class's tests.
    def setUp(self):
        cache.clear()
        self.owner = make_user("ann", email="ann@example.com")
        self.project = make_project(self.owner, live_url="https://tally.example/")
        self.beacon_u = reverse("insights:beacon", args=["u", self.owner.pk])
        self.beacon_p = reverse("insights:beacon", args=["p", self.project.pk])

    # One person counts once a day, another one separately.
    def test_a_visitor_counts_once_a_day(self):
        client = visitor()
        for _ in range(3):
            self.assertEqual(client.post(self.beacon_u).status_code, 204)
        self.assertEqual(total(Kind.PROFILE_VIEW, owner=self.owner), 1)
        visitor(ip="198.51.100.5").post(self.beacon_u)
        self.assertEqual(total(Kind.PROFILE_VIEW, owner=self.owner), 2)

    # The next day the same person counts again.
    def test_the_next_day_counts_again(self):
        client = visitor()
        client.post(self.beacon_p)
        later = timezone.now() + timedelta(days=1)
        with patch("insights.track.timezone.now", return_value=later):
            client.post(self.beacon_p)
        self.assertEqual(total(Kind.PROJECT_VIEW, project=self.project), 2)

    # The owner and staff do not count.
    def test_owner_and_staff_are_not_counted(self):
        for person in (self.owner, make_user("staffer", is_staff=True)):
            client = visitor()
            client.force_login(person)
            client.post(self.beacon_u)
            client.get(reverse("projects:visit_live", args=["ann", self.project.slug]))
        self.assertFalse(InsightCounter.objects.exists())

    # Bots, an empty UA, HEAD and prefetch do not count.
    def test_bots_empty_agents_head_and_prefetch_are_not_counted(self):
        bots = ("Googlebot/2.1 (+http://www.google.com/bot.html)", "facebookexternalhit/1.1", "curl/8.4.0",
                "Mozilla/5.0 (compatible; Bytespider)", "Slackbot-LinkExpanding 1.0", "",
                "Mozilla/5.0 HeadlessChrome/120.0", "python-httpx/0.28")
        for ua in bots:
            visitor(ua=ua).post(self.beacon_u)
        live = reverse("projects:visit_live", args=["ann", self.project.slug])
        visitor().head(live)
        visitor(HTTP_SEC_PURPOSE="prefetch;prerender").get(live)
        visitor(HTTP_PURPOSE="prefetch").post(self.beacon_u)
        visitor(HTTP_X_MOZ="prefetch").get(live)
        self.assertFalse(InsightCounter.objects.exists())

    # Drafts and hidden profiles do not count.
    def test_hidden_and_draft_objects_are_not_counted(self):
        draft = make_project(self.owner, name="Draft thing", status=Project.Status.DRAFT)
        visitor().post(reverse("insights:beacon", args=["p", draft.pk]))
        self.owner.is_suspended = True
        self.owner.save()
        visitor(ip="198.51.100.9").post(self.beacon_u)
        visitor(ip="198.51.100.10").post(self.beacon_p)
        self.assertFalse(InsightCounter.objects.exists())

    # The beacon accepts only POST with CSRF.
    def test_the_beacon_needs_post_and_csrf(self):
        self.assertEqual(visitor().get(self.beacon_u).status_code, 405)
        strict = Client(enforce_csrf_checks=True, HTTP_USER_AGENT=BROWSER)
        self.assertEqual(strict.post(self.beacon_u).status_code, 403)
        self.assertFalse(InsightCounter.objects.exists())
        self.assertEqual(visitor().post(reverse("insights:beacon", args=["x", 1])).status_code, 404)


# The counter goes up atomically.
class AtomicCounterTests(TestCase):
    """The counter goes up atomically; an insert race falls back to UPDATE."""

    # Prepare people and objects for this class's tests.
    def setUp(self):
        self.owner = make_user("ann")

    # One row a week; the counter grows.
    def test_add_creates_then_increments_one_row_per_week(self):
        for _ in range(3):
            add(Kind.PROFILE_VIEW, self.owner.pk)
        row = InsightCounter.objects.get()
        self.assertEqual((row.count, row.week_start), (3, week_start(timezone.now().date())))
        self.assertEqual(row.week_start.weekday(), 0)

    # An insert race falls back to UPDATE without losing the click.
    def test_a_concurrent_insert_falls_back_to_update(self):
        add(Kind.PROFILE_VIEW, self.owner.pk)  # the row the "other request" made
        real_update = QuerySet.update
        calls = {"n": 0}

        # Simulate a request whose first UPDATE found no row.
        def first_update_misses(qs, **kwargs):
            calls["n"] += 1
            return 0 if calls["n"] == 1 else real_update(qs, **kwargs)

        with patch.object(QuerySet, "update", first_update_misses):
            add(Kind.PROFILE_VIEW, self.owner.pk)
        self.assertEqual(InsightCounter.objects.get().count, 2)

    # The database allows no second row for the same week.
    def test_the_database_refuses_a_second_row_for_the_same_week(self):
        add(Kind.PROFILE_VIEW, self.owner.pk)
        with self.assertRaises(IntegrityError):
            InsightCounter.objects.create(kind=Kind.PROFILE_VIEW, owner=self.owner,
                                          week_start=week_start(timezone.now().date()), count=1)


# No IP, user agent or hash reaches the database or logs.
class PrivacyTests(TestCase):
    """No IP, user agent or hash reaches the database or logs."""

    # No IP or UA in the model or the logs.
    def test_no_ip_agent_or_hash_in_the_model_or_logs(self):
        cache.clear()
        owner = make_user("ann")
        field_names = {f.name for f in InsightCounter._meta.get_fields()}
        self.assertEqual(field_names, {"id", "kind", "owner", "project", "week_start", "count"})
        records = []
        handler = logging.Handler()
        handler.emit = records.append
        root = logging.getLogger()
        root.addHandler(handler)
        old_level = root.level
        root.setLevel(logging.DEBUG)
        try:
            visitor().post(reverse("insights:beacon", args=["u", owner.pk]))
        finally:
            root.removeHandler(handler)
            root.setLevel(old_level)
        stored = " ".join(str(v) for row in InsightCounter.objects.values() for v in row.values())
        self.assertNotIn(IP, stored)
        self.assertNotIn("Chrome", stored)
        for record in records:
            self.assertNotIn(IP, record.getMessage())


# Visit live and Contact go only to the saved address and count the click.
class RedirectTests(TestCase):
    """Visit live and Contact go only to the saved address and count the click."""

    # Prepare people and objects for this class's tests.
    def setUp(self):
        cache.clear()
        self.owner = make_user("ann", contact_url="mailto:ann@example.com")
        self.project = make_project(self.owner, live_url="https://tally.example/app")

    # Visit live goes only to the saved address and counts the click.
    def test_visit_live_goes_only_to_the_saved_address_and_counts(self):
        url = reverse("projects:visit_live", args=["ann", self.project.slug])
        response = visitor().get(url + "?next=https://evil.example/&url=https://evil.example/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "https://tally.example/app")
        self.assertEqual(total(Kind.LIVE_CLICK, project=self.project), 1)

    # A missing project or a draft gives 404 without counting.
    def test_visit_live_of_a_missing_or_draft_project_is_404(self):
        self.assertEqual(visitor().get(reverse("projects:visit_live", args=["ann", "nope"])).status_code, 404)
        draft = make_project(self.owner, name="Draft", status=Project.Status.DRAFT, live_url="https://d.example/")
        self.assertEqual(visitor().get(reverse("projects:visit_live", args=["ann", draft.slug])).status_code, 404)
        self.assertFalse(InsightCounter.objects.exists())

    # Contact counts for both mailto and a web address.
    def test_contact_mailto_and_web_addresses_count(self):
        response = visitor().get(reverse("accounts:contact", args=["ann"]))
        self.assertEqual(response["Location"], "mailto:ann@example.com")
        self.owner.contact_url = "https://cal.example/ann"
        self.owner.save()
        response = visitor(ip="198.51.100.2").get(reverse("accounts:contact", args=["ann"]))
        self.assertEqual(response["Location"], "https://cal.example/ann")
        self.assertEqual(total(Kind.CONTACT_CLICK, owner=self.owner), 2)


# Change from last week without division by zero.
class ChangeTests(TestCase):
    """Change from last week without division by zero."""

    # Change from last week without division by zero.
    def test_change(self):
        self.assertEqual(stats.change(0, 0), {"dir": "none", "pct": 0})
        self.assertEqual(stats.change(5, 0), {"dir": "new", "pct": 0})
        self.assertEqual(stats.change(12, 10), {"dir": "up", "pct": 20})
        self.assertEqual(stats.change(5, 10), {"dir": "down", "pct": 50})
        self.assertEqual(stats.change(7, 7), {"dir": "same", "pct": 0})


# The insights page is for the owner only.
class InsightsPageTests(TestCase):
    """The insights page is for the owner only; someone else's project gives 404; empty state and data."""

    # Prepare people and objects for this class's tests.
    def setUp(self):
        cache.clear()
        self.owner = make_user("ann")
        self.project = make_project(self.owner)
        self.other = make_user("bob")
        self.other_project = make_project(self.other, name="Bobs")
        self.url = reverse("insights:page")

    # The insights page requires sign-in.
    def test_sign_in_required(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response["Location"])

    # Empty state with a copy-link button.
    def test_empty_state(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertContains(response, "No views yet. Share your profile link")
        self.assertContains(response, "Copy profile link")
        self.assertEqual(response["Cache-Control"], "private, no-store")

    # Numbers, chart and projects with a constant number of queries.
    @override_settings(DEBUG=True, BILLING_ENABLED=True, BILLING_PROVIDER="fake")
    def test_numbers_history_and_projects(self):
        from billing.services import grant_manual

        grant_manual(self.owner, None, timezone.now() + timedelta(days=7), "", None)
        today = timezone.now().date()
        this, last = week_start(today), week_start(today) - timedelta(weeks=1)
        InsightCounter.objects.create(kind=Kind.PROFILE_VIEW, owner=self.owner, week_start=this, count=34)
        InsightCounter.objects.create(kind=Kind.PROFILE_VIEW, owner=self.owner, week_start=last, count=30)
        InsightCounter.objects.create(kind=Kind.PROJECT_VIEW, owner=self.owner, project=self.project, week_start=this, count=9)
        for n in range(4):  # more projects, same number of queries (no N+1)
            make_project(self.owner, name=f"Extra {n}")
        self.client.force_login(self.owner)
        # 6 for the page itself (history, summary, has_any, projects, their counters + the sanction check of the
        # signed-in person) and 5 from the header, plus one entitlement check shared by both Pro features.
        with self.assertNumQueries(12):
            response = self.client.get(self.url)
        self.assertNotContains(response, "No views yet")
        self.assertContains(response, ">34<")
        self.assertContains(response, "13%")  # 30 -> 34
        self.assertContains(response, "insights-chart__bar")
        self.assertContains(response, self.project.name)
        self.assertNotContains(response, "Bobs")

    # Someone else's project in ?project= gives 404; your own one needs the per-project tool.
    def test_another_persons_project_is_404(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.url + f"?project={self.other_project.slug}").status_code, 404)
        with self.settings(PRO_FEATURES_FOR_ALL=False):
            self.assertRedirects(self.client.get(self.url + f"?project={self.project.slug}"), self.url)
        with self.settings(PRO_FEATURES_FOR_ALL=True):
            self.assertContains(self.client.get(self.url + f"?project={self.project.slug}"), self.project.name)

    # The widget only on your own profile and in For You; the beacon only on other people's pages.
    @override_settings(PRO_FEATURES_FOR_ALL=False)
    def test_widget_only_on_your_own_profile_and_for_you(self):
        self.client.force_login(self.owner)
        own = self.client.get(reverse("accounts:profile", args=["ann"]))
        self.assertContains(own, "insights-widget")
        self.assertNotContains(own, "data-insight-beacon")
        other = self.client.get(reverse("accounts:profile", args=["bob"]))
        self.assertNotContains(other, "insights-widget")
        self.assertContains(other, "data-insight-beacon")
        self.assertContains(self.client.get(reverse("social:feed")), "insights-widget")
        project_page = self.client.get(self.project.get_absolute_url())
        self.assertContains(project_page, f'href="{self.url}"')


# The prune_insights command deletes counters older than 104 weeks.
class PruneTests(TestCase):
    """The prune_insights command deletes counters older than 104 weeks."""

    # Cleanup deletes only old records.
    def test_prune(self):
        owner = make_user("ann")
        today = timezone.now().date()
        old = week_start(today) - timedelta(weeks=105)
        kept = week_start(today) - timedelta(weeks=104)
        InsightCounter.objects.create(kind=Kind.PROFILE_VIEW, owner=owner, week_start=old, count=1)
        InsightCounter.objects.create(kind=Kind.PROFILE_VIEW, owner=owner, week_start=kept, count=1)
        call_command("prune_insights", stdout=open("/dev/null", "w"))
        self.assertEqual(list(InsightCounter.objects.values_list("week_start", flat=True)), [kept])

    # The ISO year and week are read from the Monday date.
    def test_iso_week_properties(self):
        row = InsightCounter(week_start=date(2026, 11, 16))
        self.assertEqual((row.iso_year, row.iso_week), (2026, 47))
        self.assertEqual(datetime(2026, 11, 22, 23, 59, tzinfo=UTC).date() - timedelta(days=6), row.week_start)
