"""Перевіряє збір кількості комітів через підроблені відповіді GitHub."""
import httpx

from django.utils import timezone

from .models import RepoLink
from .repo import RepoCheckError, run_check
from .tests import ME, RepoCheckTestCase, mock_github, person


# Перевіряє загальну кількість і збереження останнього успішного результату.
class CommitShareTests(RepoCheckTestCase):
    # Читає одну сторінку історії й враховує всі коміти незалежно від акаунта.
    def test_single_commit(self):
        github, _seen = mock_github(contributors=[[person(commits=1)]])
        with github:
            link = run_check(self.project, ME).link
        self.assertEqual((link.user_commit_count, link.total_commit_count), (1, 1))

    # Отримує загальну кількість із пагінації нефільтрованого запиту.
    def test_paginated_history(self):
        github, seen = mock_github(contributors=[[person(commits=8)]], last_page=21)
        with github:
            link = run_check(self.project, ME).link
        self.assertEqual((link.user_commit_count, link.total_commit_count), (8, 21))
        self.assertTrue(any("/commits?per_page=1&page=21" in request for request in seen))

    # Позначає частку невідомою, якщо пошук акаунта досяг ліміту сторінок.
    def test_contributor_limit_does_not_imply_zero_percent(self):
        others = [person(user_id=ME + 1 + index) for index in range(100)]
        github, _seen = mock_github(contributors=[others] * 5, last_page=2000)
        with github:
            link = run_check(self.project, ME).link
        self.assertIsNone(link.total_commit_count)

    # Зберігає нуль для порожнього репозиторію після відповіді 409.
    def test_empty_repository(self):
        github, _seen = mock_github(extra={"/repos/me/tool/commits": lambda _req: httpx.Response(409)})
        with github:
            link = run_check(self.project, ME).link
        self.assertEqual((link.user_commit_count, link.total_commit_count), (0, 0))

    # Не перезаписує число й дату при тимчасовій помилці API.
    def test_api_error_preserves_previous_sample(self):
        checked = timezone.now()
        link = RepoLink.objects.create(project=self.project, repo_full_name=self.project.repo_full_name,
                                      github_repo_id=99, is_owner=True, user_commit_count=8,
                                      total_commit_count=20, checked_at=checked)
        github, _seen = mock_github(extra={"/repos/me/tool/commits": lambda _req: httpx.Response(502)})
        with github, self.assertRaises(RepoCheckError):
            run_check(self.project, ME)
        link.refresh_from_db()
        self.assertEqual((link.user_commit_count, link.total_commit_count, link.checked_at), (8, 20, checked))
