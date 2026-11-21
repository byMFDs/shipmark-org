"""Badges and roles: who grants them, what they allow, and how they show next to names."""
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from io import StringIO

from allauth.socialaccount.models import SocialApp
from allauth.socialaccount.providers.github.provider import GitHubProvider

from django.conf import settings
from django.contrib.staticfiles import finders
from django.contrib.admin.sites import site
from django.contrib.auth import authenticate
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.contrib.sessions.middleware import SessionMiddleware
from django.core.management import CommandError, call_command
from django.db import connection
from django.template import Context, Template
from django.test import RequestFactory, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.formats import date_format

from moderation.models import AuditLog
from projects.tests import make_project

from . import badges, roles
from .admin import UserAdmin, UserBadgeInline
from .forms import SettingsForm
from .models import User, UserBadge
from .system import SYSTEM_USERNAME, system_user
from .tests import GITHUB_DATA
from .usernames import RESERVED_USERNAMES, looks_official, validate_display_name, validate_username


# Create an account for the badge checks.
def make_user(username, **extra):
    return User.objects.create_user(username=username, password="x", **extra)


# Prepare a staff member with every permission of this model.
def staff_with_all_badge_perms(username="clerk"):
    """Staff who has every Django permission on users and badges, but is not a superuser."""
    staff = make_user(username, is_staff=True)
    staff.user_permissions.set(Permission.objects.filter(content_type__app_label="accounts"))
    return User.objects.get(pk=staff.pk)  # fresh object: the permission cache is per instance


class RoleTests(TestCase):
    """Roles: who can moderate and grant badges."""
    # Create a member for the role checks.
    def setUp(self):
        self.ana = make_user("ana")

    # Check where moderator rights come from.
    def test_moderation_comes_from_the_badge_not_from_staff(self):
        staff = make_user("clerk", is_staff=True)
        self.assertFalse(roles.can_moderate(staff))
        self.assertFalse(roles.can_moderate(self.ana))
        badges.grant(self.ana, UserBadge.Kind.MODERATOR)
        self.assertTrue(roles.can_moderate(self.ana))
        self.assertTrue(roles.can_moderate(User.objects.create_superuser("boss", "b@example.com", "pw")))

    # Confirm that the team badge gives no rights.
    def test_official_badge_gives_no_permissions(self):
        badges.grant(self.ana, UserBadge.Kind.OFFICIAL)
        self.assertTrue(roles.is_official(self.ana))
        self.assertFalse(roles.can_moderate(self.ana))
        self.assertFalse(roles.can_manage_badges(self.ana))

    # Check the limits of an inactive moderator.
    def test_inactive_moderator_cannot_moderate(self):
        badges.grant(self.ana, UserBadge.Kind.MODERATOR)
        self.ana.is_active = False
        self.assertFalse(roles.can_moderate(self.ana))

    # Confirm revoking on the same object.
    def test_revoke_takes_effect_on_the_same_object(self):
        badges.grant(self.ana, UserBadge.Kind.MODERATOR)
        self.assertTrue(roles.can_moderate(self.ana))
        badges.revoke(self.ana, UserBadge.Kind.MODERATOR)
        self.assertFalse(roles.can_moderate(self.ana))

    # Check one audit entry for granting and one for revoking.
    def test_grant_and_revoke_are_logged_once(self):
        boss = User.objects.create_superuser("boss", "b@example.com", "pw")
        self.assertIsNotNone(badges.grant(self.ana, "moderator", actor=boss, note="trial"))
        self.assertIsNone(badges.grant(self.ana, "moderator", actor=boss))  # already has it
        self.assertTrue(badges.revoke(self.ana, "moderator", actor=boss))
        self.assertFalse(badges.revoke(self.ana, "moderator", actor=boss))
        log = list(AuditLog.objects.filter(target_id=str(self.ana.pk)).values_list("action", "actor", "metadata__kind"))
        self.assertEqual(sorted(log), [("badge.granted", boss.pk, "moderator"), ("badge.revoked", boss.pk, "moderator")])

    # Check the roles of a guest.
    def test_anonymous_has_no_roles(self):
        from django.contrib.auth.models import AnonymousUser
        anon = AnonymousUser()
        self.assertEqual(roles.badge_kinds(anon), frozenset())
        self.assertFalse(roles.can_moderate(anon))


class BadgeAdminTests(TestCase):
    """Badges in the admin: permissions and AuditLog entries."""
    # Prepare an administrator and a member.
    def setUp(self):
        self.boss = User.objects.create_superuser("boss", "b@example.com", "pw")
        self.ana = make_user("ana")
        self.add_url = reverse("admin:accounts_userbadge_add")

    # Check that a superuser grants a badge through the admin, with an audit entry.
    def test_superuser_grants_in_the_admin_and_it_is_logged(self):
        self.client.force_login(self.boss)
        response = self.client.post(self.add_url, {"user": self.ana.pk, "kind": "moderator", "note": "helps out"})
        self.assertEqual(response.status_code, 302)
        badge = UserBadge.objects.get(user=self.ana)
        self.assertEqual(badge.granted_by, self.boss)
        entry = AuditLog.objects.get(action="badge.granted")
        self.assertEqual((entry.actor, entry.metadata["kind"], entry.metadata["via"]), (self.boss, "moderator", "admin"))
        self.client.post(reverse("admin:accounts_userbadge_delete", args=[badge.pk]), {"post": "yes"})
        self.assertFalse(UserBadge.objects.filter(user=self.ana).exists())
        self.assertTrue(AuditLog.objects.filter(action="badge.revoked", actor=self.boss).exists())

    # Check that a badge cannot be changed even with staff permissions.
    def test_staff_with_every_permission_still_cannot_change_badges(self):
        staff = staff_with_all_badge_perms()
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse("admin:accounts_userbadge_changelist")).status_code, 200)  # can look
        response = self.client.post(self.add_url, {"user": staff.pk, "kind": "moderator"})
        self.assertEqual(response.status_code, 403)
        badge = UserBadge.objects.create(user=self.ana, kind="official")
        response = self.client.post(reverse("admin:accounts_userbadge_delete", args=[badge.pk]), {"post": "yes"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(UserBadge.objects.filter(user=staff).exists())
        self.assertTrue(UserBadge.objects.filter(pk=badge.pk).exists())

    # Check that staff see badges read-only.
    def test_user_inline_is_read_only_for_staff(self):
        request = RequestFactory().get("/")
        inline = UserBadgeInline(User, site)
        request.user = staff_with_all_badge_perms()
        self.assertTrue(inline.has_view_permission(request))
        self.assertFalse(inline.has_add_permission(request))
        self.assertFalse(inline.has_change_permission(request))
        self.assertFalse(inline.has_delete_permission(request))
        request.user = self.boss
        self.assertTrue(inline.has_add_permission(request))

    # Check that nobody can raise their own rights.
    def test_staff_cannot_make_themselves_superuser(self):
        request = RequestFactory().get("/")
        request.user = staff_with_all_badge_perms()
        readonly = UserAdmin(User, site).get_readonly_fields(request, request.user)
        for field in ("is_staff", "is_superuser", "groups", "user_permissions"):
            self.assertIn(field, readonly)
        request.user = self.boss
        self.assertNotIn("is_superuser", UserAdmin(User, site).get_readonly_fields(request, self.ana))


class GrantBadgeCommandTests(TestCase):
    """The grant_badge command."""
    # Grant and revoke a badge with the command.
    def test_grant_and_revoke(self):
        ana = make_user("ana")
        out = StringIO()
        call_command("grant_badge", "Ana", "moderator", "--note", "first", stdout=out)
        self.assertIn("Granted moderator to ana", out.getvalue())
        self.assertTrue(roles.can_moderate(User.objects.get(pk=ana.pk)))
        call_command("grant_badge", "ana", "moderator", stdout=out)
        self.assertIn("already has", out.getvalue())
        call_command("grant_badge", "ana", "moderator", "--revoke", stdout=out)
        self.assertFalse(UserBadge.objects.filter(user=ana).exists())
        self.assertEqual(AuditLog.objects.filter(metadata__via="command").count(), 2)

    # Check the command errors for an unknown account and badge kind.
    def test_unknown_user_and_kind(self):
        with self.assertRaises(CommandError):
            call_command("grant_badge", "nobody", "official")
        make_user("ana")
        with self.assertRaises(CommandError):
            call_command("grant_badge", "ana", "admin")


class SystemAccountTests(TestCase):
    """The shipmark system account."""
    # Confirm the system author and the official badge after the migration.
    def test_created_by_migration_with_the_official_badge(self):
        account = system_user()
        self.assertEqual(account.username, SYSTEM_USERNAME)
        self.assertTrue(roles.is_official(account))
        self.assertFalse(roles.can_moderate(account))
        self.assertFalse(account.has_usable_password())
        self.assertFalse(account.is_active)

    # Check that nobody can sign in to the system account.
    def test_nobody_can_sign_in_as_it(self):
        self.assertIsNone(authenticate(username=SYSTEM_USERNAME, password=""))
        self.assertFalse(self.client.login(username=SYSTEM_USERNAME, password=""))
        response = self.client.post(reverse("admin:login"), {"username": SYSTEM_USERNAME, "password": ""})
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(response.status_code, 200)


class NameRuleTests(TestCase):
    """Reserved usernames and display names."""
    # Confirm the new reserved names.
    def test_new_reserved_usernames(self):
        for name in ("shipmark", "official", "moderator", "mod", "support", "team", "staff", "news", "admin"):
            self.assertIn(name, RESERVED_USERNAMES)
            with self.assertRaises(ValidationError):
                validate_username(name)

    # Check names that look official.
    def test_official_looking_display_names(self):
        for name in ("Shipmark", "  SHIPMARK ", "Shipmark Team", "shipmark-official", "Official Shipmark",
                     "Ｓｈｉｐｍａｒｋ", "Shipmark   Support"):
            self.assertTrue(looks_official(name), name)
        for name in ("Shipmark fan", "Ship Marker", "Alice", "", "Shipmarks"):
            self.assertFalse(looks_official(name), name)

    # Check the limits on official names for ordinary accounts.
    def test_only_official_accounts_may_use_them(self):
        ana = make_user("ana")
        with self.assertRaises(ValidationError):
            validate_display_name("Shipmark Team", ana)
        badges.grant(ana, UserBadge.Kind.OFFICIAL)
        validate_display_name("Shipmark Team", ana)  # no error

    # Reject a reserved name in the settings form.
    def test_settings_form_refuses_it(self):
        ana = make_user("ana", display_name="Ana")
        form = SettingsForm({"display_name": "shipmark official", "bio": "", "website": "", "preferred_language": ""},
                            instance=ana)
        # English on purpose: a request in an earlier test of the same process may have left "uk" active
        # (the order differs in `manage.py test --parallel`).
        with translation.override("en"):
            self.assertFalse(form.is_valid())
            self.assertIn("reserved for official", form.errors["display_name"][0])

    # Check that an official name coming from GitHub is filtered out.
    def test_github_name_is_not_carried_over(self):
        request = RequestFactory().post("/signup/")
        SessionMiddleware(lambda r: None).process_request(request)
        provider = GitHubProvider(request, app=SocialApp(provider="github", client_id="id", secret="secret"))
        sociallogin = provider.sociallogin_from_response(request, {**GITHUB_DATA, "name": "Shipmark Team"})
        self.assertEqual(sociallogin.user.display_name, "")


class BadgeDisplayTests(TestCase):
    """Badges shown next to names on pages."""
    # Prepare people, projects and different badges.
    def setUp(self):
        self.ana = make_user("ana", display_name="Ana")
        self.project = make_project(self.ana, name="Quillbox")
        badges.grant(self.ana, UserBadge.Kind.OFFICIAL)

    # Confirm the badge appears in the profile, the project and lists.
    def test_profile_project_page_and_lists(self):
        for name in ("Second box", "Third box"):  # the landing lists recent projects only from three on
            make_project(self.ana, name=name)
        for url in (reverse("accounts:profile", args=["ana"]), self.project.get_absolute_url(),
                    reverse("pages:explore"), reverse("social:feed") + "?tab=latest", reverse("pages:landing")):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, "user-mark--official")
                self.assertContains(response, 'data-badge="official"')
                self.assertContains(response, 'aria-label="Verified account"')

    # Confirm the moderator mark and the plain name of other members.
    def test_moderator_label_and_nothing_for_others(self):
        badges.grant(self.ana, UserBadge.Kind.MODERATOR)
        response = self.client.get(reverse("accounts:profile", args=["ana"]))
        self.assertContains(response, 'data-badge="moderator"')
        self.assertContains(response, 'aria-label="Moderator"')
        bob = make_user("bob")
        response = self.client.get(reverse("accounts:profile", args=["bob"]))
        self.assertNotContains(response, "user-mark")

    # Check your own badge in the account menu.
    def test_account_menu_shows_my_badge(self):
        self.client.force_login(self.ana)
        response = self.client.get(reverse("accounts:settings"))
        self.assertContains(response, "user-mark--official", count=2)  # desktop menu and phone menu

    # Pin a constant number of queries for badges in rows.
    def test_badges_do_not_add_a_query_per_row(self):
        # Count the Discover queries for comparison.
        def explore_queries():
            with CaptureQueriesContext(connection) as ctx:
                self.client.get(reverse("pages:explore"))
            return len(ctx)

        few = explore_queries()
        for n in range(6):
            owner = make_user(f"maker{n}")
            badges.grant(owner, UserBadge.Kind.MODERATOR)
            make_project(owner, name=f"Thing {n}")
        self.assertEqual(explore_queries(), few)


class BadgeComponentTests(TestCase):
    """One badge component: button, tooltip, shared panel with the date.

    One component for every badge: a labelled button, a tooltip, and the shared panel with the real date."""

    # Prepare accounts for checking how badges look.
    def setUp(self):
        self.ana = make_user("ana", display_name="Ana")
        self.project = make_project(self.ana, name="Quillbox")

    # Grant a test badge of the given kind.
    def grant(self, kind, when):
        badges.grant(self.ana, kind)
        UserBadge.objects.filter(user=self.ana, kind=kind).update(granted_at=when)

    # Collect the badge buttons from the page.
    def buttons(self, html):
        return re.findall(r'<button type="button" class="user-mark user-mark--(\w+) user-mark--(\w)" data-badge="(\w+)" '
                          r'data-since="([^"]*)" data-tip="([^"]*)" aria-label="([^"]*)" aria-haspopup="dialog" '
                          r'aria-expanded="false">', html)

    # Confirm the shared rosette and the different colours of the two roles.
    def test_official_and_moderator_reuse_the_same_rosette_with_different_colours(self):
        icons = []
        for kind in ("official", "moderator"):
            with open(finders.find(f"icons/badge-{kind}.svg")) as source:
                icons.append(ET.fromstring(source.read()))
        self.assertEqual(icons[0].get("color"), "#0096FF")
        self.assertEqual(next(iter(icons[0])).get("href"), "#account-rosette")
        self.assertNotEqual(ET.tostring(icons[0]), ET.tostring(icons[1]))
        self.assertEqual(icons[1].get("viewBox"), "72.5 82 228 228")
        shield, bar = list(icons[1])
        self.assertEqual(shield.tag, "{http://www.w3.org/2000/svg}path")
        self.assertEqual(shield.get("fill"), "#FF3131")
        self.assertEqual(shield.get("d"),
                         "M184.5 82.5Q186.5 81.5 188.5 82.5C212.6 96.2 246.1 104.1 277.4 109.2"
                         "Q281 109.8 281 114V195C281 247 238 286 188.2 309.5Q186.5 310.3 184.8 309.5"
                         "C135 286 92 247 92 195V114Q92 109.8 95.6 109.2C126.9 104.1 160.4 96.2 184.5 82.5Z")
        self.assertEqual(bar.tag, "{http://www.w3.org/2000/svg}rect")
        self.assertEqual(bar.attrib, {"x": "125", "y": "173", "width": "125", "height": "23", "rx": "10",
                                    "fill": "#FFFFFF"})
        with open(finders.find("icons/account-rosette.svg")) as source:
            symbol = ET.fromstring(source.read()).find("{http://www.w3.org/2000/svg}symbol")
        self.assertEqual(symbol.get("id"), "account-rosette")
        shape, check = list(symbol)
        self.assertEqual(shape.get("d").count("Q"), 24)  # 12 crests and 12 valleys
        self.assertEqual(check.get("stroke"), "#FFFFFF")
        self.assertEqual(check.get("stroke-linecap"), "round")
        self.grant(UserBadge.Kind.OFFICIAL, timezone.now())
        self.grant(UserBadge.Kind.MODERATOR, timezone.now())
        html = self.client.get(reverse("accounts:profile", args=["ana"])).content.decode()
        self.assertEqual(html.count('id="account-rosette"'), 1)
        self.assertIn('color="#0096FF"', html)
        moderator_button = re.search(r'<button[^>]*data-badge="moderator".*?</button>', html, re.S).group()
        self.assertIn('fill="#FF3131"', moderator_button)
        self.assertIn('fill="#FFFFFF"', moderator_button)
        self.assertNotIn('<use', moderator_button)
        self.assertNotIn('color="#E0245E"', moderator_button)

    # Confirm the name, icon and real date of each kind.
    def test_each_kind_renders_with_its_label_glyph_and_the_real_date(self):
        official = timezone.make_aware(datetime(2025, 3, 3, 12, 0))
        moderator = timezone.make_aware(datetime(2026, 1, 20, 9, 30))
        self.grant(UserBadge.Kind.OFFICIAL, official)
        self.grant(UserBadge.Kind.MODERATOR, moderator)
        html = self.client.get(reverse("accounts:profile", args=["ana"])).content.decode()
        found = {kind: (since, tip, label) for _c, _s, kind, since, tip, label in self.buttons(html)}
        self.assertEqual(found["official"], (f"Verified since {date_format(official, 'DATE_FORMAT')}", "Verified account",
                                             "Verified account"))
        self.assertEqual(found["moderator"], (f"Verified since {date_format(moderator, 'DATE_FORMAT')}", "Moderator",
                                              "Moderator"))
        self.assertIn("March 3, 2025", found["official"][0])  # the date it was granted, not today
        self.assertIn('class="icon"', html)

    # Confirm the date format in the page language.
    def test_the_date_is_in_the_page_language(self):
        self.grant(UserBadge.Kind.OFFICIAL, timezone.make_aware(datetime(2025, 3, 3, 12, 0)))
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "uk"
        html = self.client.get(reverse("accounts:profile", args=["ana"])).content.decode()
        since = self.buttons(html)[0][3]
        self.assertIn("2025", since)
        self.assertIn("березня", since)
        self.assertNotIn("Verified since", since)

    # Check one shared explanation panel with a link.
    def test_one_shared_panel_per_page_with_both_texts_and_the_how_link(self):
        self.grant(UserBadge.Kind.OFFICIAL, timezone.now())
        html = self.client.get(reverse("accounts:profile", args=["ana"])).content.decode()
        self.assertEqual(html.count("data-badge-pop>"), 1)
        self.assertIn('id="badge-tpl-official"', html)
        self.assertIn('id="badge-tpl-moderator"', html)
        self.assertIn("This account is verified and operated by the Shipmark team.", html)
        self.assertIn("Affiliated with Shipmark", html)
        self.assertIn("Moderators can review reports.", html)
        self.assertIn(f'href="{reverse("pages:how_proof_works")}#badges"', html)
        self.assertIn("js/badges.js", html)
        self.assertIn('role="dialog"', html)

    # Confirm badge sizes for several components.
    def test_size_variants(self):
        self.grant(UserBadge.Kind.OFFICIAL, timezone.now())
        render = Template("{% load ui %}{% user_marks person 's' %}|{% user_marks person 'xl' %}").render(
            Context({"person": User.objects.get(pk=self.ana.pk)}))
        small, fallback = render.split("|")
        self.assertIn("user-mark--s", small)
        self.assertIn("user-mark--m", fallback)  # an unknown size falls back to the default

    # Check that ordinary members have no badges.
    def test_ordinary_people_get_no_badge_anywhere(self):
        bob = make_user("bob")
        make_project(bob, name="Plainbox")
        for url in (reverse("accounts:profile", args=["bob"]), reverse("pages:explore"), reverse("pages:landing"),
                    reverse("social:feed") + "?tab=latest"):
            with self.subTest(url=url):
                self.assertEqual(self.buttons(self.client.get(url).content.decode()), [])

    # Confirm the badge explanations in every language.
    def test_how_proof_works_explains_badges_in_every_language(self):
        for code, _name in settings.LANGUAGES:
            self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = code
            with self.subTest(language=code):
                self.assertContains(self.client.get(reverse("pages:how_proof_works")), 'id="badges"')

