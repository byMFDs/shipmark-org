"""Hallmark rules (internal project notes section 2): every row of the table, losing marks, caching, pages."""
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.profile import profile_projects, profile_stats
from moderation.models import AuditLog
from verification import domain
from verification.domain import DomainCheckError, verification_for
from verification.models import DomainVerification, RepoLink, UptimeCheck

from .models import Project
from .proof import HallmarkSet, compute_hallmarks
from .tests import make_project, make_user

V = DomainVerification


class ProofTestCase(TestCase):
    """Спільні дані й помічники для тестів марок."""
    # Готує часову мітку, власника й проєкт із посиланнями.
    def setUp(self):
        self.now = timezone.now()
        self.owner = make_user("ann")
        self.project = make_project(self.owner, live_url="https://example.com/", repo_full_name="ann/tally")

    # Перечитує проєкт із потрібними передзавантаженими полями.
    def fresh(self, project=None):
        """A new instance with the prefetches list views use, so nothing is cached between steps."""
        return (Project.objects.select_related("repo_link").prefetch_related("domain_verifications")
                .get(pk=(project or self.project).pk))

    # Обчислює актуальні штампи.
    def marks(self, project=None):
        return compute_hallmarks(self.fresh(project))

    # Додає підтверджений зв’язок із репозиторієм.
    def link(self, project=None, **extra):
        project = project or self.project
        values = {"repo_full_name": project.repo_full_name, "github_repo_id": project.pk,
                  "checked_at": self.now, "earned_at": self.now - timedelta(days=3)}
        return RepoLink.objects.create(project=project, **{**values, **extra})

    # Зберігає результат перевірки домену.
    def verify(self, project=None, confirmed_days_ago=0, status=V.Status.VERIFIED):
        row = verification_for(project or self.project, create=True)
        when = self.now - timedelta(days=confirmed_days_ago)
        row.status, row.verified_at, row.last_confirmed_at = status, when - timedelta(days=1), when
        row.save()
        return row

    # Створює задану кількість успішних і невдалих перевірок.
    def checks(self, ok, failed=0, project=None):
        UptimeCheck.objects.bulk_create(
            UptimeCheck(project=project or self.project, checked_at=self.now - timedelta(hours=3 * i + 1), ok=i < ok)
            for i in range(ok + failed)
        )


class ShapeTests(ProofTestCase):
    """Форма результату compute_hallmarks."""
    # Звіряє порядок трьох штампів і доступ за ключем.
    def test_three_marks_in_order_with_lookup_by_kind(self):
        marks = self.marks()
        self.assertIsInstance(marks, HallmarkSet)
        self.assertEqual([m.kind for m in marks], ["authored", "live", "steady"])
        self.assertIs(marks["live"], marks[1])
        self.assertEqual(marks.earned_count, 0)
        for mark in marks:
            self.assertTrue(mark.reason)
            self.assertTrue(str(mark.rule))
            self.assertIsNone(mark.earned_at)
        with self.assertRaises(KeyError):
            marks["used"]  # post-MVP: never computed, never shown

    # Перевіряє кеш обчислення на екземплярі.
    def test_cached_on_the_instance(self):
        project = self.fresh()
        first = project.hallmarks
        with self.assertNumQueries(0):
            self.assertIs(project.hallmarks, first)


class AuthoredTests(ProofTestCase):
    """Марка «Repo owner»."""
    # Звіряє результат без репозиторію.
    def test_no_repository(self):
        self.project.repo_full_name = ""
        self.project.save()
        mark = self.marks()["authored"]
        self.assertFalse(mark.earned)
        self.assertEqual(mark.reason, "No repository linked.")

    # Звіряє результат без перевірки прив’язаного репозиторію.
    def test_repository_not_checked(self):
        self.assertFalse(self.marks()["authored"].earned)

    # Зараховує підтверджене володіння репозиторієм.
    def test_owner_of_the_repository(self):
        link = self.link(is_owner=True, user_commit_count=0)
        mark = self.marks()["authored"]
        self.assertTrue(mark.earned)
        self.assertEqual(mark.earned_at, link.earned_at)
        self.assertIn("ann/tally", mark.reason)

    # Перевіряє, що самі коміти не дають штампа.
    def test_commit_count_alone_never_earns(self):
        self.link(is_owner=False, user_commit_count=500)
        self.assertFalse(self.marks()["authored"].earned)

    # Звіряє різні стани ручної перевірки.
    def test_review_states(self):
        link = self.link(is_owner=True, review_state=RepoLink.Review.NEEDS_REVIEW, review_reasons=["imported_history"])
        mark = self.marks()["authored"]
        self.assertFalse(mark.earned)
        self.assertEqual(mark.reason, "The repository is waiting for a routine manual review.")
        self.assertNotIn("import", mark.reason)  # the public reason never names the suspicion
        link.review_state = RepoLink.Review.APPROVED
        link.save()
        self.assertTrue(self.marks()["authored"].earned)
        link.review_state = RepoLink.Review.NEEDS_RECHECK
        link.save()
        self.assertFalse(self.marks()["authored"].earned)

    # Відкидає підтвердження іншого репозиторію.
    def test_link_for_another_repository_does_not_count(self):
        self.link(is_owner=True)
        self.project.repo_full_name = "ann/other"
        self.project.save()
        self.assertFalse(self.marks()["authored"].earned)

    # Зіставляє назви репозиторіїв без урахування регістру.
    def test_name_case_does_not_matter(self):
        self.link(is_owner=True, repo_full_name="Ann/Tally")
        self.assertTrue(self.marks()["authored"].earned)


class LiveTests(ProofTestCase):
    """Марка «Domain verified»."""
    # Зараховує недавнє підтвердження домену.
    def test_verified_and_recently_confirmed(self):
        row = self.verify(confirmed_days_ago=34)
        mark = self.marks()["live"]
        self.assertTrue(mark.earned)
        self.assertEqual(mark.earned_at, row.verified_at)
        self.assertIn("example.com", mark.reason)

    # Прибирає штамп після 35 днів без підтвердження.
    def test_not_confirmed_in_35_days(self):
        self.verify(confirmed_days_ago=36)
        mark = self.marks()["live"]
        self.assertFalse(mark.earned)
        self.assertIn("35 days", mark.reason)

    # Звіряє непідтверджений і відсутній домен.
    def test_pending_and_missing(self):
        self.assertEqual(self.marks()["live"].reason, "The domain has not been verified yet.")
        self.verify(status=V.Status.PENDING)
        self.assertFalse(self.marks()["live"].earned)
        self.project.live_url = ""
        self.project.save()
        self.assertEqual(self.marks()["live"].reason, "No live URL.")

    # Відхиляє IP для перевірки Live.
    def test_ip_address_cannot_be_live(self):
        self.project.live_url = "http://203.0.113.5/"
        self.project.save()
        self.assertFalse(self.marks()["live"].earned)

    # Прибирає Live після переходу на інший домен.
    def test_moving_to_another_domain_drops_live(self):
        self.verify()
        self.project.live_url = "https://other.example.org/"
        self.project.save()
        self.assertFalse(self.marks()["live"].earned)

    # Звіряє відповідність адрес із www і без.
    def test_www_counts_as_the_same_domain(self):
        self.verify()
        self.project.live_url = "https://www.example.com/app"
        self.project.save()
        self.assertTrue(self.marks()["live"].earned)

    # Звіряє втрату штампа й аудит після повторної перевірки.
    def test_lost_after_failed_reverification_and_logged(self):
        row = self.verify(confirmed_days_ago=31)
        self.assertTrue(self.marks()["live"].earned)
        with patch.object(domain, "run_method", side_effect=DomainCheckError("dns_wrong_txt")):
            self.assertEqual(domain.reverify(V.objects.get(pk=row.pk)), "removed")
        mark = self.marks()["live"]
        self.assertFalse(mark.earned)
        self.assertIn("failed re-verification", mark.reason)
        self.assertTrue(AuditLog.objects.filter(action="hallmark.live.removed", target_id=str(self.project.pk)).exists())

    # Зберігає Live при тимчасовому збої.
    def test_temporary_failure_keeps_live(self):
        row = self.verify(confirmed_days_ago=31)
        with patch.object(domain, "run_method", side_effect=DomainCheckError("dns_unavailable")):
            self.assertEqual(domain.reverify(V.objects.get(pk=row.pk)), "kept")
        self.assertTrue(self.marks()["live"].earned)


class SteadyTests(ProofTestCase):
    """Марка «Steady»."""
    # Зараховує Steady на межі 40 перевірок і 95 відсотків.
    def test_live_with_40_checks_at_95_percent(self):
        self.verify()
        self.checks(ok=38, failed=2)
        mark = self.marks()["steady"]
        self.assertTrue(mark.earned)
        self.assertIsNone(mark.earned_at)  # a rolling 30-day window has no single start date
        self.assertIn("95%", mark.reason)

    # Відхиляє Steady нижче 95 відсотків.
    def test_below_95_percent(self):
        self.verify()
        self.checks(ok=37, failed=3)
        mark = self.marks()["steady"]
        self.assertFalse(mark.earned)
        self.assertIn("92.5%", mark.reason)

    # Відхиляє Steady до 40 перевірок.
    def test_fewer_than_40_checks(self):
        self.verify()
        self.checks(ok=39)
        mark = self.marks()["steady"]
        self.assertFalse(mark.earned)
        self.assertEqual(mark.reason, "39 of 40 uptime checks so far.")

    # Відкидає перевірки поза часовим вікном.
    def test_old_checks_do_not_count(self):
        self.verify()
        UptimeCheck.objects.bulk_create(
            UptimeCheck(project=self.project, checked_at=self.now - timedelta(days=31, hours=i), ok=True)
            for i in range(50)
        )
        self.assertFalse(self.marks()["steady"].earned)

    # Перевіряє вимогу чинного Live для Steady.
    def test_requires_live(self):
        self.checks(ok=60)  # perfect uptime, but the domain was never verified
        mark = self.marks()["steady"]
        self.assertFalse(mark.earned)
        self.assertEqual(mark.reason, "Needs Domain verified first.")
        self.verify(confirmed_days_ago=36)  # verified once, but not confirmed in time
        self.assertFalse(self.marks()["steady"].earned)

    # Знімає Steady разом із Live.
    def test_lost_together_with_live(self):
        row = self.verify(confirmed_days_ago=31)
        self.checks(ok=60)
        self.assertEqual(self.marks().earned_count, 2)
        with patch.object(domain, "run_method", side_effect=DomainCheckError("meta_missing")):
            domain.reverify(V.objects.get(pk=row.pk))
        marks = self.marks()
        self.assertFalse(marks["live"].earned)
        self.assertFalse(marks["steady"].earned)


class ListTests(ProofTestCase):
    """Марки в списках."""
    # Звіряє сталі SQL-запити профільних підсумків.
    def test_profile_counts_without_extra_queries_per_project(self):
        self.link(is_owner=True)
        self.verify()
        self.checks(ok=40)
        for i in range(3):
            make_project(self.owner, name=f"Other {i}", repo_full_name=f"ann/o{i}")
        projects = profile_projects(self.owner)
        with self.assertNumQueries(1):  # only the follower count; hallmarks need nothing per project
            stats = profile_stats(self.owner, projects)
        self.assertEqual(stats["hallmarks"], 3)

    # Перевіряє компактні штампи у списку проєктів.
    def test_profile_rows_show_small_marks(self):
        self.link(is_owner=True)
        html = self.client.get(reverse("accounts:profile", args=[self.owner.username])).content.decode()
        self.assertIn("stamp--compact is-earned", html)
        self.assertEqual(html.count("stamp--compact is-unearned"), 0)


class PageTests(ProofTestCase):
    """Марки на сторінці проєкту."""
    # Перевіряє пояснення кожного повного штампа.
    def test_project_page_explains_each_mark(self):
        self.link(is_owner=True)
        response = self.client.get(self.project.get_absolute_url())
        self.assertContains(response, 'class="hallmark-info"', count=3)
        self.assertContains(response, "ann/tally is owned by the project owner&#x27;s GitHub account.")
        self.assertContains(response, "Needs Domain verified first.")
        self.assertContains(response, "needs write access to the repository")  # the rule
        self.assertContains(response, 'href="/how-proof-works/#live"')

    # Відкриває пояснення доказів англійською й українською.
    def test_how_proof_works_in_english_and_ukrainian(self):
        en = self.client.get("/how-proof-works/", headers={"Accept-Language": "en"})
        self.assertContains(en, "<h1>How proof works</h1>", html=True)
        for anchor in ("authored", "live", "steady", "self-declared"):
            self.assertContains(en, f'id="{anchor}"')
        self.assertNotContains(en, "{#")
        uk = self.client.get("/how-proof-works/", headers={"Accept-Language": "uk"})
        self.assertContains(uk, "Як працюють підтвердження")
        self.assertContains(uk, 'id="steady"')


class UnverifiedRepoLinkTests(ProofTestCase):
    """Неперевірене посилання на репозиторій не дає марки."""
    # Позначає репозиторій без чинного штампа.
    def test_repo_without_the_mark_is_labelled(self):
        response = self.client.get(self.project.get_absolute_url())
        self.assertContains(response, "https://github.com/ann/tally")
        self.assertContains(response, "Unverified link")

    # Звіряє відсутність попередження зі штампом.
    def test_repo_with_the_mark_is_not_labelled(self):
        self.link(is_owner=True)
        self.assertNotContains(self.client.get(self.project.get_absolute_url()), "Unverified link")


class RepoDomainLinkTests(ProofTestCase):
    """Факт зв'язку репозиторію з доменом."""
    # Зіставляє сайт репозиторію з підтвердженим доменом.
    def test_homepage_on_the_verified_domain(self):
        from .proof import repo_domain_link

        self.verify()
        link = self.link(is_owner=True, homepage="https://www.example.com/docs")
        self.assertEqual(repo_domain_link(self.fresh()), "homepage")
        link.homepage = "https://elsewhere.com/"
        link.save()
        self.assertIsNone(repo_domain_link(self.fresh()))

    # Перевіряє, що довідковий факт не впливає на штампи.
    def test_soft_rule_never_changes_the_marks(self):
        from .proof import repo_domain_link

        self.verify()
        self.link(is_owner=True, homepage="")
        self.assertIsNone(repo_domain_link(self.fresh()))
        marks = self.marks()
        self.assertTrue(marks["authored"].earned)
        self.assertTrue(marks["live"].earned)


class WhatWasCheckedTests(ProofTestCase):
    """Панель «Що перевірено»."""
    # Збирає тексти підтверджених фактів.
    def texts(self):
        from .proof import checked_facts

        return [fact.text for fact in checked_facts(self.fresh())]

    # Перевіряє публічні факти репозиторію й домену з датами.
    def test_verified_repo_and_domain_facts_with_dates(self):
        self.verify()
        self.link(is_owner=True, user_commit_count=12, first_commit_at=self.now - timedelta(days=90),
                  last_commit_at=self.now, repo_created_at=self.now - timedelta(days=100),
                  root_commit_at=self.now - timedelta(days=99), root_commit_sha="d" * 40, active_weeks=7,
                  homepage="https://example.com/")
        joined = " | ".join(self.texts())
        for part in ("matched by account id", "Not a fork.", "Repository created on GitHub", "First commit in its history",
                     "Commits from this account: 12", "Weeks with code changes from this account: 7",
                     "No other project here has the same history", "proven with a DNS record",
                     "website field on GitHub points to example.com"):
            self.assertIn(part, joined)
        response = self.client.get(self.project.get_absolute_url())
        self.assertContains(response, "What was checked")
        self.assertContains(response, "We cannot check who wrote the code.")

    # Зберігає приватною причину ручного розгляду.
    def test_unverified_link_and_review_never_name_the_reason(self):
        self.assertEqual(self.texts(), ["ann/tally is not verified. The project owner supplied the link."])
        self.link(is_owner=True, review_state=RepoLink.Review.NEEDS_REVIEW, review_reasons=["imported_history"])
        joined = " ".join(self.texts())
        self.assertIn("routine manual review", joined)
        self.assertNotIn("import", joined)

    # Перевіряє чесне формулювання для спільної історії.
    def test_shared_history_is_not_claimed_unique(self):
        other = make_project(make_user("bob"), name="Copy", repo_full_name="bob/copy")
        RepoLink.objects.create(project=other, repo_full_name="bob/copy", github_repo_id=999, is_owner=True,
                                root_commit_sha="e" * 40, checked_at=self.now)
        self.link(is_owner=True, root_commit_sha="e" * 40)
        self.assertNotIn("No other project here has the same history.", self.texts())

    # Ховає панель за відсутності фактів.
    def test_nothing_to_show_hides_the_panel(self):
        Project.objects.filter(pk=self.project.pk).update(repo_full_name="", live_url="")
        self.assertNotContains(self.client.get(self.project.get_absolute_url()), "What was checked")
