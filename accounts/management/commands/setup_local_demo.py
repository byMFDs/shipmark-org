# Build a local SQLite site with realistic examples and password-protected demo accounts.
import secrets
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.test.utils import override_settings
from django.utils import timezone

from accounts.models import PinnedProject, User
from billing import services
from billing.models import Plan
from community.models import Board, Reply, Thread
from insights.models import InsightCounter
from insights.track import week_start
from news.models import NewsPost
from projects.hallmark_history import record_hallmarks
from projects.models import BuildLogEntry, Project
from projects.proof import HALLMARK_KINDS
from verification.models import DomainVerification, RepoLink, UptimeCheck


# Create demo credentials only for new accounts or accounts already marked as demo data.
def demo_user(group, username, status, specialty, reset, passwords, admin=False):
    person, created = User.objects.get_or_create(username=username, defaults={
        "email": f"{username}@example.invalid", "display_name": username.removeprefix("demo-").title(),
        "terms_version_accepted": settings.TERMS_VERSION, "terms_accepted_at": timezone.now(),
        "status": status, "specialization": specialty, "is_staff": admin, "is_superuser": admin,
    })
    if not created and not person.groups.filter(pk=group.pk).exists():
        raise CommandError(f"The username {username} already belongs to another account.")
    if created or reset:
        person.groups.add(group)
        passwords[username] = secrets.token_urlsafe(12)
        person.set_password(passwords[username])
        person.save(update_fields=["password"])
    return person


# Seed past launches, build notes and weekly counters for the owner's dashboard.
def sample_projects(owner, other, now):
    launch = now - timedelta(weeks=11)
    for person, slug, title, summary, status in (
        (owner, "city-walks", "City Walks", "Find a quiet walking route near home.", Project.Status.PUBLISHED),
        (other, "tea-timer", "Tea Timer", "Brew tea for the right amount of time.", Project.Status.PUBLISHED),
        (owner, "field-notes", "Field Notes", "Keep your garden notes together.", Project.Status.DRAFT),
        (owner, "recipe-box", "Recipe Box", "Save family recipes in one place.", Project.Status.PUBLISHED),
    ):
        project, created = Project.objects.get_or_create(owner=person, slug=slug, defaults={
            "name": title, "tagline": summary, "description": summary, "status": status,
            "launched_at": launch if status == Project.Status.PUBLISHED else None,
        })
        if created and slug == "tea-timer":
            # Only "Repo owner": a linked repository, no domain.
            project.repo_full_name = "demo-member/tea-timer"
            project.save(update_fields=["repo_full_name"])
            RepoLink.objects.get_or_create(project=project, defaults={
                "repo_full_name": project.repo_full_name, "github_repo_id": -project.pk, "is_owner": True,
                "user_commit_count": 9, "total_commit_count": 9, "checked_at": now, "earned_at": launch,
            })
            record_hallmarks(project.pk, HALLMARK_KINDS, backfill=True)
        if created and slug == "recipe-box":
            # Only "Domain verified": a confirmed domain, too few uptime checks for Steady yet.
            host = "recipe-box.example.invalid"
            project.live_url = f"https://{host}/"
            project.save(update_fields=["live_url"])
            DomainVerification.objects.update_or_create(project=project, domain=host, defaults={
                "domain_key": host, "token": secrets.token_urlsafe(24), "status": "verified",
                "verified_at": now - timedelta(days=3), "last_confirmed_at": now,
            })
            UptimeCheck.objects.bulk_create([
                UptimeCheck(project=project, checked_at=now - timedelta(hours=6 * i), ok=True,
                            status_code=200, response_ms=140 + i) for i in range(8)
            ])
            record_hallmarks(project.pk, HALLMARK_KINDS, backfill=True)
        if slug != "city-walks" or not created:
            continue
        host = "city-walks.example.invalid"
        project.live_url = f"https://{host}/"
        project.featured_at = launch
        project.repo_full_name = "demo-builder/city-walks"
        project.save(update_fields=["live_url", "featured_at", "repo_full_name"])
        PinnedProject.objects.get_or_create(user=owner, project=project, defaults={"order": 0})
        RepoLink.objects.get_or_create(project=project, defaults={
            "repo_full_name": project.repo_full_name, "github_repo_id": -project.pk,
            "is_owner": True, "user_commit_count": 18, "total_commit_count": 21,
            "checked_at": now, "earned_at": launch,
        })
        DomainVerification.objects.update_or_create(project=project, domain=host, defaults={
            "domain_key": host, "token": secrets.token_urlsafe(24), "status": "verified",
            "verified_at": launch, "last_confirmed_at": now,
        })
        if not project.uptime_checks.exists():
            UptimeCheck.objects.bulk_create([
                UptimeCheck(project=project, checked_at=now - timedelta(hours=4 * i), ok=True,
                            status_code=200, response_ms=125 + i) for i in range(60)
            ])
        record_hallmarks(project.pk, HALLMARK_KINDS, backfill=True)
        for index in range(12):
            when = now - timedelta(weeks=index)
            week = week_start(when.date())
            for kind, target in (("profile_view", None), ("contact_click", None),
                                 ("project_view", project), ("live_click", project)):
                InsightCounter.objects.get_or_create(owner=owner, project=target, kind=kind, week_start=week,
                                                     defaults={"count": 36 - index * 2})
            note, created = BuildLogEntry.objects.get_or_create(project=project,
                text=f"Published walking route {12 - index} with directions and a printable map.")
            if created:
                BuildLogEntry.objects.filter(pk=note.pk).update(created_at=when)


# Expose the seed through manage.py and keep production and the old branch database out of reach.
class Command(BaseCommand):
    help = "Prepare the local demo and print its sign-in details."

    # Let the developer restore seed data and replace demo passwords.
    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Restore the sample projects and demo credentials.")

    # Migrate first, then commit the sample data together before printing credentials.
    def handle(self, *args, **options):
        if not settings.DEBUG or connection.vendor != "sqlite" or settings.SETTINGS_MODULE == "config.settings.prod":
            raise CommandError("The local demo requires DEBUG and SQLite.")
        if Path(connection.settings_dict["NAME"]).resolve() == (settings.BASE_DIR / "db.sqlite3").resolve():
            raise CommandError("Use --settings=config.settings.demo to keep the original database separate.")
        call_command("migrate", interactive=False, verbosity=0)
        passwords = {}
        reset = options["reset"]
        now = timezone.now()
        with transaction.atomic():
            group, _ = Group.objects.get_or_create(name="Shipmark local demo")
            admin = demo_user(group, "demo-admin", "not_available", "backend", reset, passwords, admin=True)
            owner = demo_user(group, "demo-builder", "open_to_work", "full_stack", reset, passwords)
            other = demo_user(group, "demo-member", "available_for_freelance", "frontend", reset, passwords)
            if reset:
                owner.projects.filter(slug__in=["city-walks", "field-notes", "recipe-box"]).delete()
                other.projects.filter(slug="tea-timer").delete()
            if not owner.contact_url:
                owner.contact_url = "mailto:demo-builder@example.invalid"
                owner.save(update_fields=["contact_url"])
            sample_projects(owner, other, now)
            board = Board.objects.get(slug="help")
            thread, _ = Thread.objects.get_or_create(board=board, author=owner, slug="walking-routes",
                defaults={"title": "Which walking route should I add next?", "body": "What makes a route easy to follow?"})
            Reply.objects.get_or_create(thread=thread, author=other, body="A map with landmarks helps me.")
            NewsPost.objects.get_or_create(slug="local-demo-launch", defaults={
                "title": "City Walks is ready to try", "body": "Open the project to see the routes and build notes.",
                "published_at": now, "created_by": admin,
            })
            with override_settings(BILLING_ENABLED=True, BILLING_PROVIDER="fake"):
                call_command("seed_fake_billing", month="9.99", year="99.90", stdout=self.stdout)
            if not services.live_subscription(owner):
                services.grant_manual(owner, Plan.objects.get(code="pro"), now + timedelta(days=30), "Local demo", admin)
        self.stdout.write(f"Member sign-in: /_dev/login/  Administration: /{settings.ADMIN_URL}")
        for name, password in passwords.items():
            self.stdout.write(f"{name}  {password}")
        if not passwords:
            self.stdout.write("Existing passwords still work. Use --reset to replace them.")
