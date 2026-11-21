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
