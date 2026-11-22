"""The Community switch in the admin: beats env, one query per HTTP request, superuser only, AuditLog."""
import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from community import flags
from community.models import Board
from moderation.models import AuditLog

from .models import SiteSettings, forget


def community_queries(captured):
    """How many queries to the site settings table were among the captured ones."""
    return sum("pages_sitesettings" in query["sql"] for query in captured.captured_queries)


class CommunitySwitchTests(TestCase):
    """The env / on / off modes: what a visitor sees."""

    # Prepare the switch and the Community routes.
    def setUp(self):
        forget()

    # Write the mode the way the admin does (one row).
    def set_mode(self, mode):
        SiteSettings(community=mode).save()

    # Check env mode without a database row.
    def test_no_row_follows_the_environment(self):
        with override_settings(COMMUNITY_ENABLED=True):
            self.assertTrue(flags.enabled())
        with override_settings(COMMUNITY_ENABLED=False):
            self.assertFalse(flags.enabled())

    # Check switching on in the database while the variable is off.
    @override_settings(COMMUNITY_ENABLED=False)
    def test_on_beats_the_environment_and_opens_every_page_and_link(self):
        self.assertEqual(self.client.get("/community/").status_code, 404)
        self.set_mode("on")
        self.assertTrue(flags.enabled())
        for url in ("/community/", "/community/rules/", reverse("community:board", args=[Board.objects.first().slug])):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        html = self.client.get("/explore/").content.decode()
        self.assertEqual(html.count('href="/community/"'), 3)  # header bar, phone menu, footer

    # Check switching off in the database while the variable is on.
    @override_settings(COMMUNITY_ENABLED=True)
    def test_off_beats_the_environment_everywhere(self):
        self.set_mode("off")
        self.assertFalse(flags.enabled())
        for url in ("/community/", "/community/rules/", "/community/new/",
                    reverse("community:board", args=[Board.objects.first().slug])):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)
        for url in ("/", "/explore/", "/news/", "/how-proof-works/", "/about/"):
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), "/community/")
        self.assertNotIn("/community/", self.client.get("/sitemap.xml").content.decode())

    # Check going back to the variable's value.
    def test_env_mode_follows_the_variable_again(self):
        self.set_mode("off")
        self.set_mode("env")
        with override_settings(COMMUNITY_ENABLED=True):
            self.assertEqual(self.client.get("/community/").status_code, 200)
        with override_settings(COMMUNITY_ENABLED=False):
            self.assertEqual(self.client.get("/community/").status_code, 404)

    # Limit the site settings to a single row.
    def test_one_row_only(self):
        self.set_mode("on")
        self.set_mode("off")
        self.assertEqual(SiteSettings.objects.count(), 1)

    # Check the setting is cached within one request.
    def test_read_once_per_request_and_never_remembered_between_requests(self):
        with CaptureQueriesContext(connection) as captured:
            self.client.get("/explore/")  # header, phone menu and footer all ask
        self.assertEqual(community_queries(captured), 1)
        self.set_mode("off")
        self.assertEqual(self.client.get("/community/").status_code, 404)
        SiteSettings.objects.filter(pk=1).update(community="on")  # another worker changed it: no save(), no forget()
        self.assertEqual(self.client.get("/community/").status_code, 200)
        SiteSettings.objects.filter(pk=1).update(community="off")
        self.assertFalse(flags.enabled())  # outside a request nothing is remembered either


class SingleSourceTests(TestCase):
    """Nothing except community/flags.py reads COMMUNITY_ENABLED directly."""

    # Check the single place that reads the flag.
    def test_only_the_flag_module_reads_the_setting(self):
        root = Path(settings.BASE_DIR)
        offenders = []
        for path in root.rglob("*.py"):
            parts = path.relative_to(root).parts
            if parts[0] in (".venv", "config", "scripts", "staticfiles") or path.name.startswith("test"):
                continue
            if path.relative_to(root).as_posix() == "community/flags.py":
                continue
            if re.search(r"settings\.COMMUNITY_ENABLED|[\"']COMMUNITY_ENABLED[\"']\s*[,)]", path.read_text()):
                offenders.append(path.relative_to(root).as_posix())
        self.assertEqual(offenders, [])


class SiteSettingsAdminTests(TestCase):
    """Settings admin: superuser only, radio buttons, changes go to the AuditLog."""

    # Prepare staff and a superuser.
    def setUp(self):
        forget()
        User = get_user_model()
        self.boss = User.objects.create_superuser("boss", "boss@example.com", "pw")
        self.staff = User.objects.create_user("staffer", password="pw", is_staff=True)

    # Refuse access to ordinary staff.
    def test_staff_cannot_open_it(self):
        self.client.force_login(self.staff)
        for name in ("admin:pages_sitesettings_add", "admin:pages_sitesettings_changelist"):
            with self.subTest(name=name):
                self.assertIn(self.client.get(reverse(name)).status_code, (302, 403))
        self.assertNotContains(self.client.get(reverse("admin:index")), "Site settings")

    # Confirm switching by a superuser and the audit entry.
    @override_settings(COMMUNITY_ENABLED=False)
    def test_superuser_switches_it_and_every_change_is_logged(self):
        self.client.force_login(self.boss)
        response = self.client.get(reverse("admin:pages_sitesettings_changelist"))
        self.assertRedirects(response, reverse("admin:pages_sitesettings_add"), fetch_redirect_response=False)
        form = self.client.get(reverse("admin:pages_sitesettings_add")).content.decode()
        for value in ("env", "on", "off"):
            self.assertIn(f'type="radio" name="community" value="{value}"', form)
        self.assertIn("COMMUNITY_ENABLED in the environment: off", form)

        self.client.post(reverse("admin:pages_sitesettings_add"), {"community": "on"})
        self.assertEqual(SiteSettings.objects.get().community, "on")
        self.assertTrue(flags.enabled())
        entry = AuditLog.objects.get(action="admin.site_settings.community")
        self.assertEqual((entry.actor, entry.metadata["previous"], entry.metadata["new"]), (self.boss, "env", "on"))

        change = reverse("admin:pages_sitesettings_change", args=[1])
        self.assertRedirects(self.client.get(reverse("admin:pages_sitesettings_changelist")), change,
                             fetch_redirect_response=False)
        self.client.post(change, {"community": "off"})
        self.client.post(change, {"community": "off"})  # saved again without a change: nothing new in the log
        log = list(AuditLog.objects.filter(action="admin.site_settings.community").order_by("pk")
                   .values_list("metadata", flat=True))
        self.assertEqual([(m["previous"], m["new"]) for m in log], [("env", "on"), ("on", "off")])
        self.assertEqual(self.client.get("/community/").status_code, 404)

    # Check that the setting cannot be deleted.
    def test_no_delete(self):
        SiteSettings(community="on").save()
        self.client.force_login(self.boss)
        self.assertEqual(self.client.get(reverse("admin:pages_sitesettings_delete", args=[1])).status_code, 403)

    # Confirm the navigation item only for a superuser.
    def test_sidebar_link_for_superusers(self):
        self.client.force_login(self.boss)
        self.assertContains(self.client.get(reverse("admin:index")), reverse("admin:pages_sitesettings_changelist"))
