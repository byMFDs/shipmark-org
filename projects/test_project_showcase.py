"""Check the case fields, edit rights, Visit live and the team's pick."""
from datetime import timedelta

from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from moderation.models import AuditLog
from verification.models import RepoLink, UptimeCheck

from .forms import ProjectForm
from .models import Project
from .tests import isolate_media, make_project, make_shot, make_user


# Check that data is saved and shown publicly.
class ProjectShowcaseTests(TestCase):
    # Create an author, a project and a second visitor.
    def setUp(self):
        cache.clear()
        self.owner = make_user("builder")
        self.other = make_user("visitor")
        self.project = make_project(self.owner, live_url="https://project.example.com/")
        self.url = self.project.get_absolute_url()
        self.edit = reverse("projects:edit", args=(self.owner.username, self.project.slug))

    # Validate the unit and number combination and the duration limits.
    def test_build_time_requires_a_value_and_unit_in_range(self):
        for value, unit, field in ((0, "days", "build_time"), (366, "days", "build_time"),
                                   (8761, "hours", "build_time"), (1, "", "build_time_unit"),
                                   ("", "hours", "build_time")):
            with self.subTest(value=value, unit=unit):
                form = ProjectForm({"name": "My project", "tagline": "Hello", "build_time": value,
                                    "build_time_unit": unit})
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    # Save all three fields, clean the HTML and include them in the export.
    def test_case_is_sanitized_and_exported(self):
        self.client.force_login(self.owner)
        text = '**Useful** [unsafe](javascript:alert%281%29) <script>alert(1)</script>'
        ai = f"{'x' * 580} **after 500**"
        response = self.client.post(self.edit, {
            "name": self.project.name, "tagline": self.project.tagline, "live_url": self.project.live_url,
            "problem": text, "ai_usage": ai, "hardest_part": "Retry failures", "build_time": 4,
            "build_time_unit": "days",
        })
        self.assertEqual(response.status_code, 302)
        response = self.client.get(self.url)
        self.assertContains(response, "<strong>Useful</strong>", html=True)
        self.assertContains(response, "<strong>after 500</strong>", html=True)
        self.assertContains(response, "4 days")
        self.assertContains(response, "self-declared")
        self.assertNotContains(response, 'href="javascript:')
        self.assertNotContains(response, "<script>alert(1)</script>")
        export = self.client.post(reverse("accounts:export")).json()["projects"][0]
        self.assertEqual(export["problem"], text)
        self.assertEqual(export["ai_usage"], ai)
        self.assertEqual(export["build_time"], 4)

    # Check all three character limits and that there is no form for another user.
    def test_case_limits_and_edit_permissions(self):
        self.client.force_login(self.other)
        data = {"name": "Moved", "tagline": "Edited", "problem": "a" * 501,
                "ai_usage": "b" * 1001, "hardest_part": "c" * 501}
        self.assertEqual(self.client.post(self.edit, data).status_code, 404)
        self.project.status = Project.Status.DRAFT
        self.project.save(update_fields=["status"])
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.client.force_login(self.owner)
        errors = self.client.post(self.edit, data).context["form"].errors
        self.assertEqual(set(errors), {"problem", "ai_usage", "hardest_part"})

    # Check the link relations and that the redirect goes only to the saved address.
    def test_visit_live_uses_only_saved_public_address(self):
        visit = reverse("projects:visit_live", args=(self.owner.username, self.project.slug))
        self.assertContains(self.client.get(self.url),
                            f'href="{visit}" target="_blank" rel="nofollow ugc noopener noreferrer"')
        result = self.client.get(visit, {"next": "https://elsewhere.example.com/"})
        self.assertEqual((result.status_code, result["Location"]), (302, self.project.live_url))
        self.project.status = Project.Status.DRAFT
        self.project.save(update_fields=["status"])
        self.assertEqual(self.client.get(visit).status_code, 404)

    # Show only a reliable share with a date, and the progress towards the uptime chart.
    def test_proof_share_and_collecting_uptime(self):
        now = timezone.now()
        self.project.repo_full_name = "builder/tool"
        self.project.save(update_fields=["repo_full_name"])
        repo = RepoLink.objects.create(project=self.project, repo_full_name=self.project.repo_full_name,
                                      github_repo_id=1, is_owner=True, user_commit_count=8,
                                      total_commit_count=20, checked_at=now)
        UptimeCheck.objects.bulk_create([UptimeCheck(project=self.project, checked_at=now - timedelta(hours=i), ok=True)
                                         for i in range(8)])
        response = self.client.get(self.url)
        self.assertContains(response, "40% of commits from this account")
        self.assertContains(response, "Collecting data · 8 of 40 checks so far")
        self.assertContains(response, "Last confirmed")
        self.assertNotContains(response, "Daily results, last 30 days")
        for denominator in (None, 4, 7):
            RepoLink.objects.filter(pk=repo.pk).update(total_commit_count=denominator)
            self.assertNotContains(self.client.get(self.url), "of commits from this account")


# Check permissions, auditing and the public places of the editorial pick.
class FeaturedTests(TestCase):
    # Check both actions through the normal admin project list.
    def test_staff_feature_and_stop_featuring(self):
        owner = make_user("builder")
        project = make_project(owner, repo_full_name="builder/project")
        RepoLink.objects.create(project=project, repo_full_name=project.repo_full_name, github_repo_id=1,
                                is_owner=True, checked_at=timezone.now())
        stronger = make_project(owner, name="Another verified project", repo_full_name="builder/other")
        RepoLink.objects.create(project=stronger, repo_full_name=stronger.repo_full_name, github_repo_id=2,
                                is_owner=True, checked_at=timezone.now())
        url = reverse("admin:projects_project_changelist")
        data = {"action": "feature", "_selected_action": str(project.pk)}
        owner.user_permissions.add(Permission.objects.get(codename="change_project"))
        self.client.force_login(owner)
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertFalse(AuditLog.objects.filter(action="admin.project.featured").exists())
        owner.is_staff = True
        owner.save(update_fields=["is_staff"])
        self.assertEqual(self.client.post(url, data).status_code, 302)
        project.refresh_from_db()
        self.assertIsNotNone(project.featured_at)
        self.assertTrue(AuditLog.objects.filter(action="admin.project.featured", actor=owner).exists())
        self.assertContains(self.client.get(url, {"featured": "yes"}), project.name)
        self.client.logout()
        self.assertEqual(self.client.get("/").context["hero"], project)
        self.assertContains(self.client.get(reverse("pages:explore")), "Featured by the team")
        self.client.force_login(owner)
        self.client.post(url, {**data, "action": "stop_featuring"})
        project.refresh_from_db()
        self.assertIsNone(project.featured_at)
        self.assertTrue(AuditLog.objects.filter(action="admin.project.unfeatured", actor=owner).exists())


# Watch the number of queries on the project page and in two admin lists.
class ShowcaseQueryTests(TestCase):
    # Create a project with Proof and an active administrator session.
    def setUp(self):
        isolate_media(self)
        self.owner = make_user("showcase-owner")
        self.project = make_project(self.owner, "Showcase")
        self.admin = make_user("showcase-admin", is_staff=True, is_superuser=True)

    # Add projects and owners with the same kinds of related data.
    def populate(self, start, end):
        for i in range(start, end):
            person = make_user(f"listed-builder-{i}")
            project = make_project(person, f"Listed {i}")
            make_shot(project)
            RepoLink.objects.create(project=project, repo_full_name=f"listed/project-{i}", github_repo_id=i,
                                    is_owner=True, checked_at=timezone.now())
            make_project(self.owner, f"Related {i}")

    # Measure the number of queries with an empty cache at the normal URL.
    def count_queries(self, url):
        cache.clear()
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        return len(queries)

    # Compare the same pages with a small and a larger number of rows.
    def test_project_detail_and_admin_lists_use_constant_queries(self):
        self.client.force_login(self.admin)
        urls = (self.project.get_absolute_url(), reverse("admin:projects_project_changelist"),
                reverse("admin:accounts_user_changelist"))
        self.populate(1, 3)
        before = [self.count_queries(url) for url in urls]
        self.populate(3, 16)
        self.assertEqual([self.count_queries(url) for url in urls], before)
