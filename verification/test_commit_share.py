"""Check collecting commit counts through fake GitHub responses."""
import httpx

from django.utils import timezone

from .models import RepoLink
from .repo import RepoCheckError, run_check
from .tests import ME, RepoCheckTestCase, mock_github, person


# Check the total count and that the last successful result is kept.
class CommitShareTests(RepoCheckTestCase):
    # Read one page of history and count every commit regardless of the account.
    def test_single_commit(self):
        github, _seen = mock_github(contributors=[[person(commits=1)]])
        with github:
            link = run_check(self.project, ME).link
        self.assertEqual((link.user_commit_count, link.total_commit_count), (1, 1))

    # Get the total count from the paging of an unfiltered request.
    def test_paginated_history(self):
        github, seen = mock_github(contributors=[[person(commits=8)]], last_page=21)
        with github:
            link = run_check(self.project, ME).link
        self.assertEqual((link.user_commit_count, link.total_commit_count), (8, 21))
        self.assertTrue(any("/commits?per_page=1&page=21" in request for request in seen))

    # Mark the share unknown if the account search hit the page limit.
    def test_contributor_limit_does_not_imply_zero_percent(self):
        others = [person(user_id=ME + 1 + index) for index in range(100)]
        github, _seen = mock_github(contributors=[others] * 5, last_page=2000)
        with github:
            link = run_check(self.project, ME).link
        self.assertIsNone(link.total_commit_count)

    # Save zero for an empty repository after a 409 response.
    def test_empty_repository(self):
        github, _seen = mock_github(extra={"/repos/me/tool/commits": lambda _req: httpx.Response(409)})
        with github:
            link = run_check(self.project, ME).link
        self.assertEqual((link.user_commit_count, link.total_commit_count), (0, 0))

    # Do not overwrite the number and date on a temporary API error.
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
