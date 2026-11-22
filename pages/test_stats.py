"""Site numbers: "<n> verified projects" in the header (who counts, threshold, cache, format, languages) and the "who is a person" rule.

The header stat "<n> verified projects" (pages/stats.py, DECISIONS §2.9): published projects of visible owners with at
least one earned hallmark (compute_hallmarks), cached for 5 minutes, shown only from PUBLIC_VERIFIED_COUNT_MIN.
The old "<n> people joined" is gone from the header; count_people() stays as the rule of who counts as a person."""
import re
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone, translation

from accounts.models import User
from accounts.system import SYSTEM_USERNAME
from projects.models import Project
from projects.tests import make_project, make_user
from verification.models import DomainVerification, RepoLink

from . import stats


def earn_repo_owner(project):
    """A verified repository link: the Repo owner mark."""
    project.repo_full_name = f"{project.owner.username}/{project.slug}"
    project.save(update_fields=["repo_full_name"])
    RepoLink.objects.create(project=project, repo_full_name=project.repo_full_name, github_repo_id=project.pk,
                            is_owner=True, checked_at=timezone.now())


def earn_domain(project):
    """A confirmed domain: the Domain verified mark."""
    host = f"{project.owner.username}-{project.slug}.example.com"
    project.live_url = f"https://{host}/"
    project.save(update_fields=["live_url"])
    now = timezone.now()
    DomainVerification.objects.create(project=project, domain=host, domain_key=host, method="dns",
                                      token=f"token-{project.pk}", status=DomainVerification.Status.VERIFIED,
                                      verified_at=now - timedelta(days=3), last_confirmed_at=now)


def verified_projects(count, owner=None):
    """`count` published projects with a mark (Repo owner and Domain verified in turn)."""
    owner = owner or make_user(f"builder{User.objects.count()}")
    for n in range(count):
        project = make_project(owner, name=f"Verified {n}")
        (earn_repo_owner if n % 2 == 0 else earn_domain)(project)


class CountingTests(TestCase):
    """Who counts as a verified project."""
    # Prepare the cache and data for checking the counter.
    def setUp(self):
        cache.clear()

    # Count only public projects of visible owners with a stamp.
    def test_only_published_projects_of_visible_owners_with_an_earned_mark(self):
        ann = make_user("ann")
        earn_repo_owner(make_project(ann, name="Owned"))
        earn_domain(make_project(ann, name="Domain"))
        make_project(ann, name="No marks")  # published, nothing earned
        earn_repo_owner(make_project(ann, name="Draft", status=Project.Status.DRAFT))
        earn_repo_owner(make_project(ann, name="Hidden", status=Project.Status.HIDDEN))
        waiting = make_project(ann, name="Waiting")
        earn_repo_owner(waiting)
        RepoLink.objects.filter(project=waiting).update(review_state=RepoLink.Review.NEEDS_REVIEW)
        earn_repo_owner(make_project(make_user("sus", is_suspended=True), name="Suspended"))
        self.assertEqual(stats.count_verified_projects(), 2)

    # Compare SQL queries for different numbers of projects.
    def test_a_fixed_number_of_queries_however_many_projects(self):
        verified_projects(3)
        with self.assertNumQueries(2):  # projects (+ repo link, uptime counts), domain rows
            self.assertEqual(stats.count_verified_projects(), 3)
        verified_projects(6)
        with self.assertNumQueries(2):
            self.assertEqual(stats.count_verified_projects(), 9)

    # Confirm the five-minute cache.
    def test_cached_for_five_minutes(self):
        verified_projects(2)
        self.assertEqual(stats.public_verified_count(), 2)
        verified_projects(1)
        with self.assertNumQueries(0):
            self.assertEqual(stats.public_verified_count(), 2)  # the cached value, not a guess
        cache.delete(stats.VERIFIED_CACHE_KEY)
        self.assertEqual(stats.public_verified_count(), 3)
        self.assertEqual(stats.VERIFIED_CACHE_SECONDS, 300)

    # Confirm the people-counting rule for local tools.
    def test_people_rule_is_kept_for_the_test_data_tools(self):
        self.assertTrue(User.objects.filter(username=SYSTEM_USERNAME).exists())  # made by a migration
        make_user("ann")
        make_user("bob", is_suspended=True)  # suspended people did join
        make_user("gone", is_active=False)
        self.assertEqual(stats.count_people(), 2)


class FormatTests(TestCase):
    """Number format."""
    # Check digit grouping up to 99,999.
    def test_exact_with_grouping_up_to_99999(self):
        with translation.override("en"):
            self.assertEqual(stats.format_count(7), "7")
            self.assertEqual(stats.format_count(12480), "12,480")
            self.assertEqual(stats.format_count(99999), "99,999")

    # Check the compact format without rounding up.
    def test_compact_above_and_never_rounded_up(self):
        with translation.override("en"):
            self.assertEqual(stats.format_count(100000), "100K")
            self.assertEqual(stats.format_count(128999), "128K")
            self.assertEqual(stats.format_count(999999), "999K")
            self.assertEqual(stats.format_count(1_250_000), "1.2M")
            self.assertEqual(stats.format_count(2_000_000), "2M")
            self.assertEqual(stats.format_count(12_345_678), "12M")

    # Confirm grouping and shortening in translations.
    def test_other_languages_group_and_shorten_their_own_way(self):
        with translation.override("uk"):
            self.assertEqual(stats.format_count(12480).replace("\xa0", " "), "12 480")
            self.assertEqual(stats.format_count(128999).replace("\xa0", " "), "128 тис.")
        with translation.override("de"):
            self.assertEqual(stats.format_count(12480), "12.480")


@override_settings(PUBLIC_HEADER_STAT_ENABLED=True, PUBLIC_VERIFIED_COUNT_MIN=3)
class HeaderTests(TestCase):
    """The number in the header."""
    # Prepare the input data of the header counter.
    def setUp(self):
        cache.clear()

    # Collect the value and the visible text in the header.
    def stat(self, html):
        match = re.search(r'<p class="site-count" title="([^"]+)">(.*?)</p>', html, re.S)
        return match and (match.group(1), match.group(2))

    # Check the number, the hint and the full name.
    def test_header_shows_the_number_with_tooltip_and_full_label(self):
        verified_projects(3)
        html = self.client.get("/explore/").content.decode()
        title, body = self.stat(html)
        self.assertEqual(title, "Published projects with at least one earned hallmark")
        self.assertIn('<span class="visually-hidden">3 verified projects</span>', body)
        self.assertIn('data-count-to="3">3</span>', body)
        self.assertIn('aria-hidden="true"', body)
        self.assertIn("js/count.js", html)
        self.assertEqual(html.count('class="site-count"'), 2)  # the bar and the phone menu
        for word in ("live", "pulse", "online", "joined"):
            self.assertNotIn(word, body)

    # Check there is no old people counter.
    def test_the_people_count_is_gone(self):
        for name in ("ann", "bob", "cid", "dan"):
            make_user(name)
        html = self.client.get("/explore/").content.decode()
        self.assertNotIn("joined", html)
        self.assertIsNone(self.stat(html))  # people do not count, verified projects do (there are none)

    # Confirm the counter's plurals in every language.
    def test_plurals_in_every_language(self):
        verified_projects(3)
        for code, _name in settings.LANGUAGES:
            self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = code
            with self.subTest(language=code):
                _title, body = self.stat(self.client.get("/explore/").content.decode())
                hidden = re.search(r'<span class="visually-hidden">([^<]+)</span>', body).group(1)
                self.assertIn("3", hidden)
                self.assertNotIn("%(", hidden)
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "uk"
        for count, word in ((3, "перевірені проєкти"), (5, "перевірених проєктів")):
            cache.clear()
            verified_projects(count - stats.count_verified_projects())
            with self.subTest(count=count):
                self.assertIn(word, self.stat(self.client.get("/explore/").content.decode())[1])

    # Check there is no animation of the compact number.
    def test_compact_numbers_do_not_count_up(self):
        cache.set(stats.VERIFIED_CACHE_KEY, 250_000, 60)
        _title, body = self.stat(self.client.get("/explore/").content.decode())
        self.assertIn("250K", body)
        self.assertNotIn("data-count-to", body)
        self.assertIn("250,000 verified projects", body)

    # Hide the number below the threshold.
    @override_settings(PUBLIC_VERIFIED_COUNT_MIN=9)
    def test_hidden_until_the_minimum_is_reached(self):
        verified_projects(8)
        self.assertIsNone(self.stat(self.client.get("/explore/").content.decode()))
        verified_projects(1)
        cache.clear()
        self.assertIsNotNone(self.stat(self.client.get("/explore/").content.decode()))

    # Confirm the starting threshold of nine projects.
    def test_the_default_minimum_is_nine(self):
        source = (settings.BASE_DIR / "config" / "settings" / "base.py").read_text()
        self.assertIn('PUBLIC_VERIFIED_COUNT_MIN = env.int("PUBLIC_VERIFIED_COUNT_MIN", default=9)', source)
        self.assertNotIn("PUBLIC_USER_COUNT", source)

    # Check the counter can be switched off.
    @override_settings(PUBLIC_HEADER_STAT_ENABLED=False)
    def test_switched_off(self):
        verified_projects(5)
        self.assertIsNone(self.stat(self.client.get("/explore/").content.decode()))
