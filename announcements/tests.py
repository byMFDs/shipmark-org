"""Tests of announcements: one live window, shown once per person, safe text, the admin."""
import io
from datetime import timedelta
from html.parser import HTMLParser

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from projects.tests import make_user

from .models import Announcement, AnnouncementView, validate_link

WINDOW = 'id="announcement"'


class TagCollector(HTMLParser):
    """Collect every real tag and its attributes (escaped text is not a tag)."""

    # Start with an empty list.
    def __init__(self):
        super().__init__()
        self.tags = []

    # Keep each opening tag.
    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, attrs))


# Create an announcement that is live now unless told otherwise.
def make_announcement(**fields):
    now = timezone.now()
    values = {"title": "Ship Week starts Monday", "body": "Bring **one** project.",
              "starts_at": now - timedelta(minutes=5), "ends_at": now + timedelta(days=1)}
    values.update(fields)
    return Announcement.objects.create(**values)


class AnnouncementDisplayTests(TestCase):
    """Which pages carry the window, and for whom."""

    # Start every test with an empty cache and a member.
    def setUp(self):
        cache.clear()
        self.member = make_user("reader")

    # A signed-in person sees it on the next page load, and never again after the script reports it.
    def test_shown_once_to_a_signed_in_person(self):
        announcement = make_announcement()
        self.client.force_login(self.member)
        page = self.client.get("/explore/")
        self.assertContains(page, WINDOW)
        self.assertContains(page, "Ship Week starts Monday")
        self.assertContains(page, "data-signed-in")
        self.assertEqual(self.client.post(reverse("announcements:seen", args=[announcement.pk])).status_code, 204)
        self.client.post(reverse("announcements:seen", args=[announcement.pk]))  # a second tab: still one row
        self.assertEqual(AnnouncementView.objects.filter(user=self.member, announcement=announcement).count(), 1)
        for path in ("/explore/", "/builders/", "/news/"):
            with self.subTest(path=path):
                self.assertNotContains(self.client.get(path), WINDOW)

    # After the end time nobody sees it, and a late report records nothing.
    def test_not_shown_after_expiry(self):
        announcement = make_announcement(starts_at=timezone.now() - timedelta(days=2),
                                         ends_at=timezone.now() - timedelta(seconds=1))
        self.assertNotContains(self.client.get("/"), WINDOW)
        self.client.force_login(self.member)
        self.assertNotContains(self.client.get("/explore/"), WINDOW)
        self.client.post(reverse("announcements:seen", args=[announcement.pk]))
        self.assertFalse(AnnouncementView.objects.exists())

    # An announcement that ends meanwhile disappears on the very next page load.
    def test_expiry_is_checked_against_the_clock(self):
        announcement = make_announcement()
        self.assertContains(self.client.get("/"), WINDOW)
        Announcement.objects.filter(pk=announcement.pk).update(ends_at=timezone.now() - timedelta(seconds=1))
        self.assertNotContains(self.client.get("/"), WINDOW)

    # Switched off or not started yet: hidden.
    def test_not_shown_when_inactive_or_scheduled(self):
        make_announcement(is_active=False)
        make_announcement(title="Later", starts_at=timezone.now() + timedelta(hours=1))
        self.assertNotContains(self.client.get("/"), WINDOW)

    # Turning it off in the admin hides it at once.
    def test_switching_off_hides_it_at_once(self):
        announcement = make_announcement()
        self.assertContains(self.client.get("/"), WINDOW)
        announcement.is_active = False
        announcement.save()
        self.assertNotContains(self.client.get("/"), WINDOW)

    # Only one window at a time: the newest live announcement.
    def test_newest_live_one_wins(self):
        make_announcement(title="Older news")
        make_announcement(title="Newest news")
        page = self.client.get("/").content.decode()
        self.assertEqual(page.count(WINDOW), 1)
        self.assertIn("Newest news", page)
        self.assertNotIn("Older news", page)

    # Guests: the page carries the id for the browser's own "seen" list; the server keeps only a counter.
    def test_guest_once_only_logic(self):
        announcement = make_announcement()
        guest = Client()
        page = guest.get("/")
        self.assertContains(page, f'data-announcement="{announcement.pk}"')
        self.assertNotContains(page, "data-signed-in")
        self.assertContains(page, "js/announcement.js")
        self.assertEqual(guest.post(reverse("announcements:seen", args=[announcement.pk])).status_code, 204)
        announcement.refresh_from_db()
        self.assertEqual(announcement.guest_views, 1)
        self.assertFalse(AnnouncementView.objects.exists())
        with open("static/js/announcement.js", encoding="utf-8") as script:
            source = script.read()
        self.assertIn('STORAGE_KEY = "announcements-seen"', source)
        self.assertIn("seenIds().includes(id)", source)

    # The guest counter stops growing after many reports from one address.
    def test_guest_counter_is_rate_limited(self):
        announcement = make_announcement()
        for _ in range(40):
            self.client.post(reverse("announcements:seen", args=[announcement.pk]))
        announcement.refresh_from_db()
        self.assertEqual(announcement.guest_views, 30)

    # The report needs a POST with the CSRF token.
    def test_seen_needs_post_and_csrf(self):
        announcement = make_announcement()
        url = reverse("announcements:seen", args=[announcement.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.member)
        self.assertEqual(strict.post(url).status_code, 403)
        self.assertFalse(AnnouncementView.objects.exists())

    # Script, raw HTML and javascript: links in the text never reach the page.
    def test_body_is_xss_safe(self):
        make_announcement(
            title='<img src=x onerror="alert(1)">',
            body='<script>alert("x")</script>\n\n<img src=x onerror=alert(2)>\n\n[click](javascript:alert(3)) '
                 '<a href="https://example.com" onclick="alert(4)">ok</a>',
        )
        html = self.client.get("/").content.decode()
        window = html[html.index(WINDOW):html.index("</dialog>")]
        parser = TagCollector()
        parser.feed(window)
        self.assertNotIn("script", [tag for tag, _attrs in parser.tags])
        self.assertNotIn("img", [tag for tag, _attrs in parser.tags])
        for tag, attrs in parser.tags:
            for name, value in attrs:
                with self.subTest(tag=tag, attribute=name):
                    self.assertFalse(name.startswith("on"))
                    self.assertFalse((value or "").strip().lower().startswith("javascript:"))
        self.assertIn("&lt;img src=x onerror=", window)  # the title is shown as text

    # Sign-in and error pages never carry the window.
    def test_skipped_on_sign_in_and_error_pages(self):
        make_announcement()
        self.assertNotContains(self.client.get("/login/"), WINDOW)
        self.assertNotContains(self.client.get("/this-page-does-not-exist-at-all/x/y/"), WINDOW, status_code=404)


class AnnouncementModelTests(TestCase):
    """Validation of links and times."""

    # Only site paths and http(s) addresses are accepted as links.
    def test_link_validation(self):
        for good in ("/news/", "https://example.com/x", "http://example.com"):
            validate_link(good)
        for bad in ("javascript:alert(1)", "//evil.example", "data:text/html,x", "/\\evil", "ftp://x"):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                validate_link(bad)

    # The end must come after the start.
    def test_end_after_start(self):
        now = timezone.now()
        with self.assertRaises(ValidationError):
            Announcement(title="x", starts_at=now, ends_at=now).full_clean()

    # The default window is one day.
    def test_default_window_is_one_day(self):
        announcement = Announcement.objects.create(title="Default")
        self.assertAlmostEqual((announcement.ends_at - announcement.starts_at).total_seconds(), 86400, delta=5)


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
                             "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class AnnouncementAdminTests(TestCase):
    """The admin list, the form with a picture, and views."""

    # A superuser signs in to the admin.
    def setUp(self):
        cache.clear()
        self.boss = get_user_model().objects.create_superuser("boss", "boss@example.com", "pw")
        self.client.force_login(self.boss)

    # The list shows title, status, dates and the number of views.
    def test_list_shows_status_and_views(self):
        announcement = make_announcement(guest_views=3)
        AnnouncementView.objects.create(announcement=announcement, user=make_user("viewer"))
        page = self.client.get(reverse("admin:announcements_announcement_changelist"))
        self.assertContains(page, "Ship Week starts Monday")
        self.assertContains(page, "Live")
        row = page.context["cl"].result_list[0]
        self.assertEqual(row.member_views, 1)
        self.assertEqual(page.context["cl"].model_admin.views_total(row), 4)

    # A picture is re-encoded to WebP on save and the preview shows the sanitized text.
    def test_create_with_image_and_preview(self):
        buffer = io.BytesIO()
        Image.new("RGB", (40, 20), "#B6FF3B").save(buffer, format="PNG")
        upload = SimpleUploadedFile("photo.png", buffer.getvalue(), content_type="image/png")
        now = timezone.now()
        response = self.client.post(reverse("admin:announcements_announcement_add"), {
            "title": "With a picture", "body": "Hello <b>there</b>", "image": upload, "image_alt": "A lime card",
            "link_url": "/news/", "link_text": "Read the news", "is_active": "on",
            "starts_at_0": now.strftime("%Y-%m-%d"), "starts_at_1": "00:00:00",
            "ends_at_0": (now + timedelta(days=2)).strftime("%Y-%m-%d"), "ends_at_1": "00:00:00",
        })
        self.assertEqual(response.status_code, 302, response.content[:2000])
        announcement = Announcement.objects.get()
        self.assertTrue(announcement.image.name.startswith("announcements/"))
        self.assertTrue(announcement.image.name.endswith(".webp"))
        self.assertEqual((announcement.image_width, announcement.image_height), (40, 20))
        change = self.client.get(reverse("admin:announcements_announcement_change", args=[announcement.pk]))
        self.assertContains(change, "&lt;b&gt;there&lt;/b&gt;")
        self.assertContains(change, "Read the news")
