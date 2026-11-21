"""Mail tests: flag, queue and sending, opt-in and unsubscribe, headers, language, digest, alerts, webhook."""
import base64
import hmac
import importlib
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.core import mail, signing
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import clear_url_caches, reverse
from django.utils import timezone

from accounts.shipweek import week_start
from moderation.models import AuditLog
from projects.models import BuildLogEntry, HallmarkRecord
from projects.tests import make_project, make_user
from social.models import Follow
from support.models import SupportMessage
from support.notify import notify_inbox
from verification.models import DomainVerification, UptimeCheck

from . import alerts
from .digest import queue_digests, queue_follower_summaries
from .models import DigestLog, EmailOutbox, EmailPreferences
from .outbox import enqueue
from .sending import MAX_ATTEMPTS, send_due
from .tokens import confirm_token, unsubscribe_token

Kind = EmailOutbox.Kind
ON = override_settings(EMAIL_NOTIFICATIONS_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                       DEFAULT_FROM_EMAIL="Shipmark <hello@shipmark.org>")
MONDAY = datetime(2026, 11, 23, 7, 0, tzinfo=UTC)  # ISO week 48; last week is 47


# A project with a confirmed domain (for alerts).
def live_project(owner, name="Tally"):
    project = make_project(owner, name=name, live_url="https://tally.example/")
    now = timezone.now()
    DomainVerification.objects.create(project=project, domain="tally.example", domain_key="tally.example",
                                      token=f"tok-{project.pk}", status=DomainVerification.Status.VERIFIED,
                                      verified_at=now, last_confirmed_at=now)
    return project


@override_settings(EMAIL_NOTIFICATIONS_ENABLED=False)
class FlagOffTests(TestCase):
    """Flag off: nothing is queued and there are no settings pages."""

    # Prepare people and objects for this class's tests.
    def setUp(self):
        self.user = make_user("ann", email="ann@example.com")

    # With the flag off nothing is queued and the pages are 404.
    def test_nothing_is_queued_or_sent_and_pages_are_404(self):
        self.assertIsNone(enqueue(self.user, Kind.STEADY_EARNED, {"project_name": "X", "project_url": "/"}))
        project = live_project(self.user)
        alerts.hallmarks_changed(project.pk, {"live": "lost"})
        check = UptimeCheck.objects.create(project=project, checked_at=timezone.now(), ok=False)
        alerts.uptime_checked(project, check)
        EmailPreferences.objects.create(user=self.user, digest=True, new_followers=True)
        queue_digests(now=MONDAY, force=True)
        queue_follower_summaries()
        send_due()
        self.assertFalse(EmailOutbox.objects.exists())
        self.assertFalse(DigestLog.objects.exists())
        self.assertEqual(len(mail.outbox), 0)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("emails:settings")).status_code, 404)
        self.assertNotContains(self.client.get(reverse("accounts:settings")), reverse("emails:settings"))
        token = confirm_token(self.user.pk, "x@example.com")
        self.assertEqual(self.client.get(reverse("emails:confirm", args=[token])).status_code, 404)


class SupportNoticeTests(TestCase):
    """The support email to the team uses the same mechanism and does not depend on the flag."""

    # The support email goes through the anymail backend.
    @override_settings(EMAIL_BACKEND="anymail.backends.test.EmailBackend", SUPPORT_INBOX_EMAIL="team@example.com",
                       EMAIL_NOTIFICATIONS_ENABLED=False)
    def test_support_notice_goes_through_anymail(self):
        message = SupportMessage.objects.create(email="visitor@example.com", body="Hello there", category="other")
        self.assertTrue(notify_inbox(message.pk))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["team@example.com"])


@ON
class QueueAndHeadersTests(TestCase):
    """Queue: unsubscribe headers, HTML and text, the person's language, retries, who gets no emails."""

    # Prepare people and objects for this class's tests.
    def setUp(self):
        cache.clear()
        self.user = make_user("ann", email="ann@example.com")
        self.project = live_project(self.user)

    # Queue a "Steady earned" email.
    def queue(self, user=None):
        return enqueue(user or self.user, Kind.STEADY_EARNED, alerts._project_context(self.project), project=self.project)

    # Unsubscribe headers, HTML without pictures, direct links.
    def test_list_unsubscribe_headers_html_and_text(self):
        row = self.queue()
        token = unsubscribe_token(self.user.pk, "project_alerts")
        self.assertIn(reverse("emails:unsubscribe_one_click", args=[token]), row.headers["List-Unsubscribe"])
        self.assertEqual(row.headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")
        self.assertEqual(send_due()["sent"], 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.to, ["ann@example.com"])
        self.assertEqual(sent.extra_headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")
        self.assertIn(reverse("emails:unsubscribe", args=[token]), sent.body)
        html = sent.alternatives[0][0]
        self.assertIn("color-scheme", html)
        self.assertNotIn("<img", html)  # no tracking pixels, no remote images
        self.assertIn(self.project.get_absolute_url(), html)  # direct links, no redirect service
        row.refresh_from_db()
        self.assertEqual(row.status, EmailOutbox.Status.SENT)

    # The email is in the person's language.
    def test_email_language_follows_the_person(self):
        self.user.preferred_language = "uk"
        self.user.save()
        row = self.queue()
        self.assertEqual(row.language, "uk")
        self.assertIn("отримав", row.subject)
        self.assertNotIn("earned Steady", row.subject)

    # Blocked, address-less, undeliverable and unsubscribed people get no emails.
    def test_blocked_unknown_and_undeliverable_people_get_nothing(self):
        suspended = make_user("sus", email="sus@example.com", is_suspended=True)
        no_mail = make_user("nomail", email="")
        bounced = make_user("bounced", email="b@example.com")
        EmailPreferences.objects.create(user=bounced, undeliverable_email="b@example.com", undeliverable_reason="bounced")
        off = make_user("off", email="off@example.com")
        EmailPreferences.objects.create(user=off, project_alerts=False)
        for person in (suspended, no_mail, bounced, off):
            self.assertIsNone(self.queue(person), person.username)

    # Unsubscribing after queueing cancels the email.
    def test_unsubscribed_after_queueing_is_cancelled_at_send_time(self):
        self.queue()
        EmailPreferences.objects.create(user=self.user, project_alerts=False)
        self.assertEqual(send_due()["cancelled"], 1)
        self.assertEqual(len(mail.outbox), 0)

    # Errors are retried with a delay, then Failed.
    def test_failures_retry_with_a_delay_then_stop(self):
        row = self.queue()
        with patch("django.core.mail.backends.locmem.EmailBackend.send_messages", side_effect=OSError("down")):
            self.assertEqual(send_due()["retry"], 1)
            row.refresh_from_db()
            self.assertEqual((row.status, row.attempts), (EmailOutbox.Status.PENDING, 1))
            self.assertEqual(send_due()["retry"], 0)  # not due yet
            for _ in range(MAX_ATTEMPTS):
                EmailOutbox.objects.filter(pk=row.pk).update(next_attempt_at=timezone.now())
                send_due()
        row.refresh_from_db()
        self.assertEqual(row.status, EmailOutbox.Status.FAILED)
        self.assertIn("OSError", row.last_error)


@ON
class UnsubscribeTests(TestCase):
    """Unsubscribe with a signed token: the page, resubscribing, one-click, forgery."""

    # Prepare people and objects for this class's tests.
    def setUp(self):
        self.user = make_user("ann", email="ann@example.com")
        EmailPreferences.objects.create(user=self.user, digest=True, project_alerts=True)
        self.token = unsubscribe_token(self.user.pk, "digest")

    # GET changes nothing; POST unsubscribes and can resubscribe.
    def test_get_changes_nothing_post_unsubscribes_and_resubscribes(self):
        url = reverse("emails:unsubscribe", args=[self.token])
        response = self.client.get(url)
        self.assertContains(response, "Unsubscribe from these emails?")
        self.assertTrue(EmailPreferences.objects.get().digest)
        self.client.post(url, {"action": "unsubscribe"})
        prefs = EmailPreferences.objects.get()
        self.assertFalse(prefs.digest)
        self.assertTrue(prefs.project_alerts)  # other kinds stay
        response = self.client.post(url, {"action": "subscribe"})
        self.assertContains(response, "Subscribed again.")
        self.assertTrue(EmailPreferences.objects.get().digest)

    # Only an explicit one-click request from a mail client may disable the category.
    def test_one_click_requires_the_mail_client_confirmation(self):
        url = reverse("emails:unsubscribe_one_click", args=[self.token])
        for fields in ({}, {"List-Unsubscribe": "preview"}):
            with self.subTest(fields=fields):
                self.assertEqual(self.client.post(url, fields).status_code, 400)
                self.assertTrue(EmailPreferences.objects.get().digest)

    # One-click unsubscribe works without CSRF or sign-in.
    def test_one_click_post_needs_no_csrf_and_no_sign_in(self):
        client = Client(enforce_csrf_checks=True)
        url = reverse("emails:unsubscribe_one_click", args=[self.token])
        response = client.post(url, {"List-Unsubscribe": "One-Click"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(EmailPreferences.objects.get().digest)
        self.assertRedirects(client.get(url), reverse("emails:unsubscribe", args=[self.token]),
                             fetch_redirect_response=False)

    # Forged and foreign tokens are refused.
    def test_forged_tokens_are_refused(self):
        forged = self.token[:-2] + ("AA" if not self.token.endswith("AA") else "BB")
        other_category = signing.Signer(salt="something-else").sign_object({"u": self.user.pk, "c": "digest"})
        confirm_as_unsubscribe = confirm_token(self.user.pk, "ann@example.com")
        for token in (forged, other_category, confirm_as_unsubscribe, "nonsense"):
            with self.subTest(token=token[:20]):
                self.assertEqual(self.client.post(reverse("emails:unsubscribe", args=[token]),
                                                  {"action": "unsubscribe"}).status_code, 404)
                self.assertEqual(Client(enforce_csrf_checks=True).post(
                    reverse("emails:unsubscribe_one_click", args=[token])).status_code, 404)
        self.assertTrue(EmailPreferences.objects.get().digest)

    # Refuse a real signed link after its 90 days are over.
    def test_unsubscribe_tokens_expire(self):
        old = timezone.now() - timedelta(days=91)
        with patch("django.core.signing.time.time", return_value=old.timestamp()):
            token = unsubscribe_token(self.user.pk, "digest")
        response = self.client.post(reverse("emails:unsubscribe_one_click", args=[token]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(EmailPreferences.objects.get().digest)


@ON
class SettingsAndConfirmTests(TestCase):
    """The Notifications section: default values, a custom address with confirmation."""

    # Prepare people and objects for this class's tests.
    def setUp(self):
        self.user = make_user("ann", email="ann@example.com")
        self.client.force_login(self.user)

    # Default values and the link in the navigation.
    def test_defaults_and_nav_link(self):
        response = self.client.get(reverse("emails:settings"))
        self.assertContains(response, "ann@example.com")
        form = response.context["form"]
        self.assertEqual({k: form[k].value() for k in ("digest", "project_alerts", "new_followers", "news")},
                         {"digest": False, "project_alerts": True, "new_followers": False, "news": False})
        self.assertContains(self.client.get(reverse("accounts:settings")), reverse("emails:settings"))

    # A new address works only after confirmation.
    def test_a_new_address_needs_its_link(self):
        response = self.client.post(reverse("emails:settings"), {"project_alerts": "on", "custom_email": "me@work.example"})
        self.assertEqual(response.status_code, 302)
        confirm = EmailOutbox.objects.get(kind=Kind.CONFIRM)
        self.assertEqual(confirm.to_email, "me@work.example")
        self.assertNotIn("List-Unsubscribe", confirm.headers)
        prefs = EmailPreferences.objects.get()
        self.assertIsNone(prefs.custom_email_confirmed_at)
        project = live_project(self.user)
        alert = enqueue(self.user, Kind.STEADY_EARNED, alerts._project_context(project))
        self.assertEqual(alert.to_email, "ann@example.com")  # not confirmed yet: still the GitHub address
        token = confirm_token(self.user.pk, "me@work.example")
        self.client.logout()
        preview = self.client.get(reverse("emails:confirm", args=[token]))
        self.assertContains(preview, "Confirm this address?")
        self.assertNotContains(preview, "me@work.example")
        self.client.post(reverse("emails:confirm", args=[token]))
        prefs.refresh_from_db()
        self.assertIsNotNone(prefs.custom_email_confirmed_at)
        fresh = type(self.user).objects.get(pk=self.user.pk)
        alert = enqueue(fresh, Kind.STEADY_EARNED, alerts._project_context(project))
        self.assertEqual(alert.to_email, "me@work.example")

    # An expired or forged confirmation is refused.
    def test_expired_or_forged_confirmation_is_refused(self):
        EmailPreferences.objects.create(user=self.user, custom_email="me@work.example")
        old = timezone.now() - timedelta(days=4)
        with patch("django.core.signing.time.time", return_value=old.timestamp()):
            expired = confirm_token(self.user.pk, "me@work.example")
        for token in (expired, confirm_token(self.user.pk, "other@work.example"), "junk"):
            self.client.post(reverse("emails:confirm", args=[token]))
            self.assertEqual(self.client.get(reverse("emails:confirm", args=[token])).status_code, 404)
        self.assertIsNone(EmailPreferences.objects.get().custom_email_confirmed_at)


@ON
class DigestTests(TestCase):
    """Digest: only for people who turned it on; one a week; "nothing to say" means no email."""

    # Prepare people and objects for this class's tests.
    def setUp(self):
        cache.clear()
        self.user = make_user("ann", email="ann@example.com")
        EmailPreferences.objects.create(user=self.user, digest=True)
        self.friend = make_user("bob", email="bob@example.com")
        Follow.objects.create(follower=self.user, following=self.friend)

    # Nothing to say: no email, but a log entry.
    def test_nothing_to_say_sends_nothing_but_is_logged(self):
        counts = queue_digests(now=MONDAY)
        self.assertEqual(counts["skipped"], 1)
        self.assertFalse(EmailOutbox.objects.exists())
        self.assertEqual(DigestLog.objects.get().status, DigestLog.Status.SKIPPED)

    # One digest a week, and only Monday to Wednesday.
    def test_one_digest_per_week_and_only_monday_to_wednesday(self):
        last_week = MONDAY - timedelta(days=3)
        project = make_project(self.friend, name="Friend app")
        Project = type(project)
        Project.objects.filter(pk=project.pk).update(launched_at=last_week)
        queue_digests(now=MONDAY)
        queue_digests(now=MONDAY + timedelta(hours=5))
        queue_digests(now=MONDAY + timedelta(days=1))
        self.assertEqual(EmailOutbox.objects.filter(kind=Kind.DIGEST).count(), 1)
        digest = EmailOutbox.objects.get(kind=Kind.DIGEST)
        self.assertIn("Week 47", digest.subject)
        self.assertIn("Friend app", digest.body_text)
        self.assertEqual(DigestLog.objects.get().week_start, week_start(MONDAY) - timedelta(weeks=1))
        DigestLog.objects.all().delete()
        self.assertEqual(queue_digests(now=MONDAY + timedelta(days=4))["queued"], 0)  # Friday: not due

    # A digest only for people who turned it on.
    def test_digest_is_opt_in(self):
        EmailPreferences.objects.filter(user=self.user).update(digest=False)
        BuildLogEntry.objects.create(project=make_project(self.friend, name="Friend app"), text="Shipped")
        self.assertEqual(queue_digests(now=MONDAY, force=True)["queued"], 0)

    # The digest command runs without errors.
    def test_command_runs(self):
        call_command("send_weekly_digest", stdout=open("/dev/null", "w"))


@ON
class ProjectAlertTests(TestCase):
    """Alerts: domain lost, site down (rate-limited) and back up, Steady."""

    # Prepare people and objects for this class's tests.
    def setUp(self):
        cache.clear()
        self.owner = make_user("ann", email="ann@example.com")
        self.project = live_project(self.owner)

    # Record an uptime check and pass it to the alerts.
    def check(self, ok, when):
        check = UptimeCheck.objects.create(project=self.project, checked_at=when, ok=ok, status_code=200 if ok else 503)
        alerts.uptime_checked(self.project, check)

    # Queued email kinds in order.
    def kinds(self):
        return list(EmailOutbox.objects.order_by("pk").values_list("kind", flat=True))

    # "Not responding" after two failures, at most once a day, and "back up".
    def test_down_after_two_failures_at_most_once_a_day_and_back_up(self):
        start = timezone.now() - timedelta(hours=20)
        self.check(False, start)
        self.assertEqual(self.kinds(), [])
        self.check(False, start + timedelta(hours=3))
        self.check(False, start + timedelta(hours=6))
        self.assertEqual(self.kinds(), [Kind.SITE_DOWN])
        self.check(True, start + timedelta(hours=9))
        self.assertEqual(self.kinds(), [Kind.SITE_DOWN, Kind.SITE_UP])
        self.check(False, start + timedelta(hours=12))
        self.check(False, start + timedelta(hours=15))  # down again within 24 h of the last "down" email
        self.check(True, start + timedelta(hours=18))  # not announced, so no "back up" either
        self.assertEqual(self.kinds(), [Kind.SITE_DOWN, Kind.SITE_UP])

    # Losing the domain after a check gives one email.
    def test_domain_lost_by_a_check_queues_one_email(self):
        domain = self.project.domain_verifications.get()
        with self.captureOnCommitCallbacks(execute=True):
            domain.status = DomainVerification.Status.FAILED
            domain.last_checked_at = timezone.now()
            domain.save()
        self.assertEqual(self.kinds(), [Kind.DOMAIN_LOST])
        self.assertTrue(HallmarkRecord.objects.filter(project=self.project, kind="live", lost_at__isnull=False).exists())

    # The owner's own edits send no emails.
    def test_owner_edits_do_not_email(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.project.domain_verifications.all().delete()
        self.assertEqual(self.kinds(), [])

    # Steady earned/lost; domain + Steady is one email.
    def test_steady_changes(self):
        alerts.hallmarks_changed(self.project.pk, {"steady": "earned"})
        alerts.hallmarks_changed(self.project.pk, {"steady": "lost"})
        alerts.hallmarks_changed(self.project.pk, {"live": "lost", "steady": "lost"})  # one email for both
        self.assertEqual(self.kinds(), [Kind.STEADY_EARNED, Kind.STEADY_LOST, Kind.DOMAIN_LOST])
        self.assertIn("Steady needs Domain verified", EmailOutbox.objects.order_by("pk").last().body_text)


@ON
class FollowerSummaryTests(TestCase):
    """New followers: at most one summary email a day."""

    # A follower summary at most once a day.
    def test_once_a_day(self):
        owner = make_user("ann", email="ann@example.com")
        EmailPreferences.objects.create(user=owner, new_followers=True)
        for name in ("bob", "cat"):
            Follow.objects.create(follower=make_user(name), following=owner)
        self.assertEqual(queue_follower_summaries()["queued"], 1)
        Follow.objects.create(follower=make_user("dan"), following=owner)
        self.assertEqual(queue_follower_summaries()["queued"], 0)
        later = timezone.now() + timedelta(hours=25)
        self.assertEqual(queue_follower_summaries(now=later)["queued"], 1)
        self.assertIn("2 people started following you", EmailOutbox.objects.order_by("pk").first().body_text)
        self.assertIn("1 person started following you", EmailOutbox.objects.order_by("pk").last().body_text)


@ON
class WebhookTests(TestCase):
    """Bounce webhook: no route without a secret; refusal without the right Basic auth; a bounce marks the address."""

    # Reload the routes with the current settings.
    def reload_urls(self):
        import config.urls
        import emails.urls
        importlib.reload(emails.urls)
        importlib.reload(config.urls)
        clear_url_caches()

    # Restore the routes to the normal settings.
    def tearDown(self):
        self.reload_urls()

    # Without a secret there is no webhook route.
    def test_without_secret_there_is_no_route(self):
        self.reload_urls()
        self.assertEqual(self.client.post("/email/webhooks/postmark/tracking/", {}).status_code, 404)

    # The webhook requires Basic auth; a bounce stops emails.
    def test_with_secret_auth_is_required_and_bounces_stop_email(self):
        user = make_user("ann", email="ann@example.com")
        with override_settings(EMAIL_PROVIDER="postmark", ANYMAIL_WEBHOOK_SECRET="hook:s3cret",
                               ANYMAIL={"WEBHOOK_SECRET": "hook:s3cret"}):
            self.reload_urls()
            url = "/email/webhooks/postmark/tracking/"
            self.assertEqual(self.client.head(url).status_code, 405)
            self.assertEqual(self.client.post("/email/webhooks/postmark/inbound/", {}).status_code, 404)
            self.assertEqual(self.client.post(url, "x" * (256 * 1024 + 1), content_type="application/json").status_code, 413)
            payload = json.dumps({"RecordType": "Bounce", "Type": "HardBounce", "Email": "ann@example.com",
                                  "BouncedAt": "2026-11-21T10:00:00Z", "MessageID": "abc"})
            refused = self.client.post(url, payload, content_type="application/json")
            self.assertIn(refused.status_code, (400, 403))
            wrong = self.client.post(url, payload, content_type="application/json",
                                     HTTP_AUTHORIZATION="Basic " + base64.b64encode(b"hook:nope").decode())
            self.assertIn(wrong.status_code, (400, 403))
            self.assertFalse(EmailPreferences.objects.exists())
            ok = self.client.post(url, payload, content_type="application/json",
                                  HTTP_AUTHORIZATION="Basic " + base64.b64encode(b"hook:s3cret").decode())
            self.assertEqual(ok.status_code, 200)
            updated_at = EmailPreferences.objects.get(user=user).updated_at
            self.assertEqual(self.client.post(url, payload, content_type="application/json",
                                             HTTP_AUTHORIZATION="Basic " + base64.b64encode(b"hook:s3cret").decode()).status_code, 200)
            self.assertEqual(EmailPreferences.objects.get(user=user).updated_at, updated_at)
        prefs = EmailPreferences.objects.get(user=user)
        self.assertEqual((prefs.undeliverable_email, prefs.undeliverable_reason), ("ann@example.com", "bounced"))
        self.assertIsNone(enqueue(user, Kind.FOLLOWERS, {"followers": [], "total": 1, "more": 0, "profile_url": "/"}))

    # Resend rejects a changed body and an old signature before parsing the event.
    def test_resend_checks_raw_body_signature_and_timestamp(self):
        make_user("resend-member", email="ann@example.com")
        key = b"a dedicated local webhook key"
        secret = "whsec_" + base64.b64encode(key).decode()
        with override_settings(EMAIL_PROVIDER="resend", RESEND_WEBHOOK_SIGNING_SECRET=secret,
                               ANYMAIL_WEBHOOK_SECRET="hook:s3cret", ANYMAIL={"WEBHOOK_SECRET": "hook:s3cret"}):
            self.reload_urls()
            path = "/email/webhooks/resend/tracking/"
            body = json.dumps({"type": "email.bounced", "created_at": "2026-11-21T10:00:00Z",
                               "data": {"email_id": "email_123", "to": ["ann@example.com"]}}).encode()
            now = int(timezone.now().timestamp())
            for timestamp, data, status in ((now - 301, body, 400), (now, body + b" ", 400), (now, body, 200)):
                with self.subTest(expected_status=status):
                    digest = hmac.digest(key, f"event-123.{timestamp}.".encode() + body, "sha256")
                    response = self.client.post(path, data, content_type="application/json", headers={
                        "Authorization": "Basic " + base64.b64encode(b"hook:s3cret").decode(),
                        "Svix-Id": "event-123", "Svix-Timestamp": str(timestamp),
                        "Svix-Signature": "v1," + base64.b64encode(digest).decode(),
                    })
                    self.assertEqual(response.status_code, status)
                    self.assertEqual(EmailPreferences.objects.exists(), status == 200)


@ON
class AdminTests(TestCase):
    """Admin: a test email to the administrator (POST), resending with AuditLog, a row on the home page."""

    # Prepare people and objects for this class's tests.
    def setUp(self):
        from django.conf import settings
        self.admin = make_user("boss", email="boss@example.com", is_staff=True, is_superuser=True)
        self.client.force_login(self.admin)
        self.base = "/" + settings.ADMIN_URL

    # A test email to the administrator and the mail row on the admin home.
    def test_send_test_email_and_dashboard(self):
        url = reverse("admin:emails_emailoutbox_send_test_email")
        self.assertContains(self.client.get(url), "boss@example.com")
        self.assertEqual(len(mail.outbox), 0)  # GET sends nothing
        self.client.post(url)
        self.assertEqual(mail.outbox[0].to, ["boss@example.com"])
        self.assertTrue(AuditLog.objects.filter(action="admin.email.test").exists())
        self.assertContains(self.client.get(self.base), "Emails sent, last 7 days")

    # Resending puts the email back in the queue with an AuditLog entry.
    def test_retry_failed(self):
        user = make_user("ann", email="ann@example.com")
        row = EmailOutbox.objects.create(user=user, to_email="ann@example.com", kind=Kind.FOLLOWERS, language="en",
                                         subject="s", body_text="t", body_html="h", status=EmailOutbox.Status.FAILED,
                                         attempts=MAX_ATTEMPTS)
        self.client.post(reverse("admin:emails_emailoutbox_changelist"),
                         {"action": "retry_sending", "_selected_action": [row.pk]})
        row.refresh_from_db()
        self.assertEqual((row.status, row.attempts), (EmailOutbox.Status.PENDING, 0))
        self.assertTrue(AuditLog.objects.filter(action="admin.email.retry").exists())


class PruneTests(TestCase):
    """Finished emails live 90 days, the digest log a year; the queue is not touched."""

    # Cleanup deletes only old records.
    def test_prune(self):
        from .sending import prune
        user = make_user("ann", email="ann@example.com")
        old = timezone.now() - timedelta(days=91)
        common = dict(user=user, to_email="ann@example.com", kind=Kind.FOLLOWERS, language="en", subject="s",
                      body_text="t", body_html="h")
        EmailOutbox.objects.create(**common, status=EmailOutbox.Status.SENT, created_at=old)
        pending = EmailOutbox.objects.create(**common, status=EmailOutbox.Status.PENDING, created_at=old)
        fresh = EmailOutbox.objects.create(**common, status=EmailOutbox.Status.SENT)
        DigestLog.objects.create(user=user, week_start=week_start(old), status="skipped",
                                 created_at=timezone.now() - timedelta(days=400))
        self.assertEqual(prune(), 2)
        self.assertEqual(set(EmailOutbox.objects.values_list("pk", flat=True)), {pending.pk, fresh.pk})


class ExportTests(TestCase):
    """The export includes aggregated insights and email settings."""

    # The export includes insights and email settings.
    def test_export(self):
        from accounts.export import build_export
        from insights.models import InsightCounter
        user = make_user("ann", email="ann@example.com")
        EmailPreferences.objects.create(user=user, digest=True)
        InsightCounter.objects.create(kind="profile_view", owner=user, week_start=week_start(timezone.now()), count=3)
        data = build_export(user)
        self.assertEqual(data["insights"][0]["count"], 3)
        self.assertTrue(data["email"]["settings"]["weekly_digest"])
