# Exercise the local sign-in page and the safety checks before a demo database is changed.
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User


# Verify that the command checks its environment before running migrations.
class DemoGuardTests(TestCase):
    # Production and other databases must refuse even when the developer requests a reset.
    def test_refuses_unsafe_environments(self):
        for debug, vendor in [(False, "sqlite"), (True, "postgresql")]:
            with self.subTest(debug=debug, vendor=vendor), override_settings(DEBUG=debug), patch(
                "accounts.management.commands.setup_local_demo.connection.vendor", vendor
            ), patch("accounts.management.commands.setup_local_demo.call_command") as migrate:
                with self.assertRaises(CommandError):
                    call_command("setup_local_demo", reset=True, stdout=StringIO())
                migrate.assert_not_called()

    # The ordinary development and production URL configuration has no demo login.
    def test_main_site_has_no_demo_sign_in(self):
        self.assertEqual(self.client.get("/_dev/login/").status_code, 404)

    # Test real password authentication for both marked and ordinary accounts.
    @override_settings(DEBUG=True, ROOT_URLCONF="config.demo_urls")
    def test_password_sign_in_requires_demo_membership(self):
        if connection.vendor != "sqlite":
            self.assertEqual(self.client.get("/_dev/login/").status_code, 404)
            return
        user = User.objects.create_user("demo-user", password="sample-password")
        url = reverse("demo_login")
        fields = {"username": user.username, "password": "sample-password"}
        self.assertEqual(self.client.post(url, fields).status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        user.groups.add(Group.objects.create(name="Shipmark local demo"))
        self.assertEqual(self.client.post(url, fields).status_code, 302)
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))


# Run the whole local demo seed in the test database and check what a developer gets.
@override_settings(DEBUG=True, BILLING_ENABLED=True, BILLING_PROVIDER="fake", BILLING_CURRENCY="usd")
class DemoSeedTests(TestCase):
    # Run setup_local_demo without the migrate step (the test database is already migrated).
    def seed(self, **options):
        from django.core.management import call_command as real_call

        # Pass every command through except migrate.
        def without_migrate(name, *args, **kwargs):
            if name != "migrate":
                return real_call(name, *args, **kwargs)
        out = StringIO()
        with patch("accounts.management.commands.setup_local_demo.call_command", side_effect=without_migrate):
            call_command("setup_local_demo", stdout=out, **options)
        return out.getvalue()

    # Test: the seed creates people, projects with different stamp sets, Pro and 9.99 prices, and can run again.
    def test_seed_creates_varied_examples_and_is_idempotent(self):
        if connection.vendor != "sqlite":
            self.skipTest("The local demo runs only on SQLite.")
        from billing import services
        from billing.models import Plan
        from projects.models import Project
        from projects.proof import compute_hallmarks

        first = self.seed()
        for name in ("demo-admin", "demo-builder", "demo-member"):
            self.assertIn(name, first)
        stamps = {project.slug: {mark.kind for mark in compute_hallmarks(project) if mark.earned}
                  for project in Project.objects.filter(slug__in=["city-walks", "tea-timer", "recipe-box"])}
        self.assertEqual(stamps, {"city-walks": {"authored", "live", "steady"}, "tea-timer": {"authored"},
                                  "recipe-box": {"live"}})
        self.assertEqual(Project.objects.get(slug="field-notes").status, Project.Status.DRAFT)
        plan = Plan.objects.get(code="pro")
        self.assertEqual((plan.monthly_amount, plan.yearly_amount), (999, 9990))
        self.assertIsNotNone(services.live_subscription(User.objects.get(username="demo-builder")))
        counts = (User.objects.count(), Project.objects.count())
        second = self.seed()
        self.assertIn("Existing passwords still work", second)
        self.assertEqual((User.objects.count(), Project.objects.count()), counts)
