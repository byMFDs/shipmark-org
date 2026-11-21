"""Наскрізні тести адмінки upgrade: суперкористувач відкриває списки, форми й дії кожного нового адмін-класу."""
from datetime import timedelta
from html.parser import HTMLParser

from django.contrib import admin
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from accounts.models import User
from billing import services as billing_services
from emails.models import DigestLog, EmailOutbox, EmailPreferences
from insights.models import InsightCounter
from moderation.models import AuditLog
from pages.models import SiteSettings, forget
from projects.models import HallmarkRecord, Project
from projects.tests import make_project, make_user


# Збирає поля форми адмінки так, як їх надіслав би браузер (без JavaScript).
class AdminFormParser(HTMLParser):
    """Reads the first form whose id ends with "_form" (the admin's add/change form) into POST data."""

    # Початковий стан: поза формою, жодних полів.
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.inside = False
        self.done = False
        self.data = {}
        self.select = None
        self.option = None
        self.textarea = None

    # Додає значення до поля (поля зі списком значень — M2M, кілька чекбоксів).
    def add(self, name, value):
        if name:
            self.data.setdefault(name, []).append(value)

    # Відкривні теги: форма, поля введення, списки, текстові області.
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form" and not self.done and (attrs.get("id") or "").endswith("_form"):
            self.inside = True
        if not self.inside or "disabled" in attrs:
            return
        if tag == "input":
            kind = (attrs.get("type") or "text").lower()
            if kind in ("submit", "button", "image", "reset", "file"):
                return
            if kind in ("checkbox", "radio") and "checked" not in attrs:
                return
            self.add(attrs.get("name"), attrs.get("value", "on" if kind == "checkbox" else ""))
        elif tag == "select":
            self.select = {"name": attrs.get("name"), "multiple": "multiple" in attrs, "options": [], "chosen": []}
        elif tag == "option" and self.select is not None:
            self.option = [attrs.get("value"), "selected" in attrs, ""]
        elif tag == "textarea":
            self.textarea = [attrs.get("name"), ""]

    # Текст усередині option і textarea.
    def handle_data(self, data):
        if self.option is not None:
            self.option[2] += data
        if self.textarea is not None:
            self.textarea[1] += data

    # Закривні теги: зберігає вибрані варіанти, текст і кінець форми.
    def handle_endtag(self, tag):
        if tag == "option" and self.option is not None and self.select is not None:
            value = self.option[0] if self.option[0] is not None else self.option[2].strip()
            self.select["options"].append(value)
            if self.option[1]:
                self.select["chosen"].append(value)
            self.option = None
        elif tag == "select" and self.select is not None:
            chosen = self.select["chosen"] or ([] if self.select["multiple"] else self.select["options"][:1])
            for value in chosen:
                self.add(self.select["name"], value)
            self.select = None
        elif tag == "textarea" and self.textarea is not None:
            self.add(self.textarea[0], self.textarea[1].removeprefix("\n"))
            self.textarea = None
        elif tag == "form" and self.inside:
            self.inside, self.done = False, True


# Дані форми зі сторінки адмінки з потрібними замінами.
def form_data(response, **overrides):
    parser = AdminFormParser()
    parser.feed(response.content.decode())
    data = {**parser.data, **{key: value if isinstance(value, list) else [value] for key, value in overrides.items()}}
    data["_save"] = ["Save"]
    return data


# Спільні дані: суперкористувач, автор з проєктом, історією штампів, контактом і Pro.
@override_settings(DEBUG=True, BILLING_ENABLED=True, BILLING_PROVIDER="fake", EMAIL_NOTIFICATIONS_ENABLED=True)
class UpgradeAdminTestCase(TestCase):
    # Створює людей і записи для кожного розділу.
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("root-admin", is_superuser=True, is_staff=True, email="root@example.com")
        cls.owner = make_user("maker", display_name="Maker", contact_url="https://maker.example.com/hire",
                              email="maker@example.com")
        cls.project = make_project(cls.owner, name="Relay", live_url="https://relay.example.com",
                                   problem="Slow invoices", ai_usage="Cursor for the parser")
        now = timezone.now()
        HallmarkRecord.objects.create(project=cls.project, kind="live", first_earned_at=now - timedelta(days=9),
                                      last_confirmed_at=now)
        cls.outbox = EmailOutbox.objects.create(user=cls.owner, to_email="maker@example.com", kind="digest",
                                                language="en", subject="Your week", body_text="Hi", body_html="<p>Hi</p>",
                                                status=EmailOutbox.Status.FAILED, attempts=3, last_error="SMTPError")
        cls.digest = DigestLog.objects.create(user=cls.owner, week_start=now.date() - timedelta(days=now.weekday()),
                                              status=DigestLog.Status.values[0])
        cls.prefs = EmailPreferences.objects.create(user=cls.owner, digest=True)
        cls.counter = InsightCounter.objects.create(kind=InsightCounter.Kind.values[0], owner=cls.owner,
                                                    project=cls.project, week_start=cls.digest.week_start, count=4)

    # Вхід суперкористувача перед кожним тестом.
    def setUp(self):
        forget()
        self.client.force_login(self.admin)

    # URL адмінки для моделі.
    def url(self, model, view, *args):
        return reverse(f"admin:{model._meta.app_label}_{model._meta.model_name}_{view}", args=args)

    # Виконує дію списку для вибраних записів і повертає сторінку після переходу.
    def act(self, model, name, *objects):
        return self.client.post(self.url(model, "changelist"),
                                {"action": name, "_selected_action": [obj.pk for obj in objects]}, follow=True)

    # Перевіряє сторінку лише для читання: список, перегляд, POST без права зміни, заборона додавання.
    def assert_read_only(self, model, obj, *queries):
        for query in ("", *queries):
            with self.subTest(model=model.__name__, query=query):
                self.assertEqual(self.client.get(self.url(model, "changelist") + query).status_code, 200)
        self.assertEqual(self.client.get(self.url(model, "change", obj.pk)).status_code, 200)
        self.assertEqual(self.client.post(self.url(model, "change", obj.pk), {"_save": "Save"}).status_code, 403)
        self.assertEqual(self.client.get(self.url(model, "add")).status_code, 403)


# Пошта й статистика: черга з діями, журнал дайджестів, налаштування людей, лічильники — лише читання.
class EmailAndInsightAdminTests(UpgradeAdminTestCase):
    # Черга листів: фільтри, перегляд, повторна відправка з AuditLog і тестовий лист.
    def test_email_outbox(self):
        self.assert_read_only(EmailOutbox, self.outbox, "?status__exact=failed", "?kind__exact=digest", "?q=maker")
        response = self.act(EmailOutbox, "retry_sending", self.outbox)
        self.assertContains(response, "1 email is back in the queue.")
        self.outbox.refresh_from_db()
        self.assertEqual(self.outbox.status, EmailOutbox.Status.PENDING)
        self.assertTrue(AuditLog.objects.filter(action="admin.email.retry").exists())
        send = reverse("admin:emails_emailoutbox_send_test_email")
        self.assertContains(self.client.get(send), "root@example.com")
        response = self.client.post(send, follow=True)
        self.assertContains(response, "Test email handed to the mail provider")
        self.assertEqual([m.to for m in mail.outbox], [["root@example.com"]])

    # Журнал дайджестів і налаштування листів: лише перегляд.
    def test_digest_log_and_preferences(self):
        self.assert_read_only(DigestLog, self.digest, "?q=maker")
        self.assert_read_only(EmailPreferences, self.prefs, "?digest__exact=1")

    # Лічильники статистики: лише перегляд, з фільтром і навігацією за датою.
    def test_insight_counters(self):
        week = self.counter.week_start
        self.assert_read_only(InsightCounter, self.counter, f"?kind__exact={self.counter.kind}",
                              f"?week_start__year={week.year}&week_start__month={week.month}", "?q=Relay")


# Налаштування сайту: перший рядок через форму додавання, далі лише зміна, кожен перемикач — в AuditLog.
class SiteSettingsAdminTests(UpgradeAdminTestCase):
    # Список веде на форму, додавання і зміна працюють, видалити й додати другий рядок не можна.
    def test_site_settings_add_and_change(self):
        changelist = self.url(SiteSettings, "changelist")
        self.assertRedirects(self.client.get(changelist), self.url(SiteSettings, "add"))
        page = self.client.get(self.url(SiteSettings, "add"))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(self.client.post(self.url(SiteSettings, "add"), form_data(page, community="on")).status_code, 302)
        row = SiteSettings.objects.get()
        self.assertRedirects(self.client.get(changelist), self.url(SiteSettings, "change", row.pk))
        page = self.client.get(self.url(SiteSettings, "change", row.pk))
        self.assertContains(page, "Community right now")
        self.assertEqual(self.client.post(self.url(SiteSettings, "change", row.pk),
                                          form_data(page, community="off")).status_code, 302)
        row.refresh_from_db()
        self.assertEqual((row.community, row.updated_by), ("off", self.admin))
        self.assertEqual(AuditLog.objects.filter(action="admin.site_settings.community").count(), 2)
        self.assertEqual(self.client.get(self.url(SiteSettings, "add")).status_code, 403)
        self.assertEqual(self.client.get(self.url(SiteSettings, "delete", row.pk)).status_code, 403)


# Проєкти: черга Featured з Pro, форми додавання й зміни з новими полями, усі дії списку.
class ProjectAdminTests(UpgradeAdminTestCase):
    # Список, фільтри черги Featured, додавання й зміна через форми адмінки.
    def test_project_pages_and_forms(self):
        billing_services.grant_manual(self.owner, None, timezone.now() + timedelta(days=5), "", self.admin)
        changelist = self.url(Project, "changelist")
        for query in ("", "?featured=no", "?featured=yes", "?featured=no&pro_owner=yes", "?featured=no&o=1",
                      "?status__exact=published", "?q=relay"):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(changelist + query).status_code, 200)
        self.assertContains(self.client.get(changelist + "?featured=no"), "owner has Pro")

        page = self.client.get(self.url(Project, "add"))
        self.assertEqual(page.status_code, 200)
        data = form_data(page, owner=str(self.owner.pk), name="Ledger", slug="ledger", tagline="Books in one tap",
                         status="draft", build_time="3", build_time_unit=page.context["adminform"].form.fields[
                             "build_time_unit"].choices[-1][0])
        self.assertEqual(self.client.post(self.url(Project, "add"), data).status_code, 302)
        self.assertTrue(Project.objects.filter(owner=self.owner, slug="ledger", status="draft").exists())

        change = self.url(Project, "change", self.project.pk)
        page = self.client.get(change)
        self.assertContains(page, "authored: no")  # computed from the checks, not from the history rows
        response = self.client.post(change, form_data(page, tagline="Invoices that chase themselves", status="hidden"))
        self.assertEqual(response.status_code, 302)
        self.project.refresh_from_db()
        self.assertEqual((self.project.tagline, self.project.problem, self.project.status),
                         ("Invoices that chase themselves", "Slow invoices", "hidden"))
        self.assertTrue(AuditLog.objects.filter(action="moderation.project.status_changed").exists())

    # Дії: відбір і зняття відбору, приховати й повернути, відновити й видалити прибраний.
    def test_project_actions(self):
        self.assertEqual(self.act(Project, "feature", self.project).status_code, 200)
        self.project.refresh_from_db()
        self.assertIsNotNone(self.project.featured_at)
        self.act(Project, "stop_featuring", self.project)
        self.project.refresh_from_db()
        self.assertIsNone(self.project.featured_at)
        self.assertEqual(AuditLog.objects.filter(action__startswith="admin.project.").count(), 2)
        self.assertContains(self.act(Project, "hide", self.project), "Hid 1 project.")
        self.assertContains(self.act(Project, "unhide", self.project), "Made 1 project visible again.")
        removed = make_project(self.owner, name="Gone", status=Project.Status.REMOVED)
        self.assertContains(self.act(Project, "restore", removed), "Restored 1 project.")
        Project.objects.filter(pk=removed.pk).update(status=Project.Status.REMOVED)
        self.assertContains(self.act(Project, "purge", removed), "Deleted 1 removed project for good.")
        self.assertFalse(Project.objects.filter(pk=removed.pk).exists())


# Користувачі: нові колонки, фільтри, історія штампів, форми додавання й зміни, дії.
class UserAdminTests(UpgradeAdminTestCase):
    # Список з колонками доказів, форма додавання і форма зміни з історією штампів.
    def test_user_pages_and_forms(self):
        changelist = self.url(User, "changelist")
        for query in ("", "?status__exact=open", "?specialization__exact=web", "?is_suspended__exact=0", "?q=maker"):
            with self.subTest(query=query):
                self.assertEqual(self.client.get(changelist + query).status_code, 200)
        self.assertContains(self.client.get(changelist), "Verified projects")

        page = self.client.get(self.url(User, "add"))
        data = form_data(page, username="newcomer", password1="a-long-pass-phrase-42", password2="a-long-pass-phrase-42")
        self.assertEqual(self.client.post(self.url(User, "add"), data).status_code, 302)
        self.assertTrue(User.objects.filter(username="newcomer").exists())

        change = self.url(User, "change", self.owner.pk)
        page = self.client.get(change)
        self.assertContains(page, "Relay · Domain verified")
        response = self.client.post(change, form_data(page, headline="Ships invoicing tools"))
        self.assertEqual(response.status_code, 302)
        self.owner.refresh_from_db()
        self.assertEqual((self.owner.headline, self.owner.contact_url),
                         ("Ships invoicing tools", "https://maker.example.com/hire"))

    # Дії: призупинити, повернути, очистити контакт (з AuditLog).
    def test_user_actions(self):
        self.assertContains(self.act(User, "suspend", self.owner), "Suspended 1 user.")
        self.assertContains(self.act(User, "unsuspend", self.owner), "Unsuspended 1 user.")
        self.act(User, "clear_contact", self.owner)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.contact_url, "")
        self.assertTrue(AuditLog.objects.filter(action="moderation.user.contact_cleared").exists())


# Страхувальна сітка: кожен зареєстрований розділ адмінки відкривається без помилки сервера.
class EveryAdminOpensTests(UpgradeAdminTestCase):
    # Головна, кожен список, кожна форма додавання й зміна наявного запису.
    def test_every_registered_admin_page_opens(self):
        self.assertContains(self.client.get(reverse("admin:index")), "Active Pro")
        for model, model_admin in admin.site._registry.items():
            request = self.client.get(self.url(model, "changelist")).wsgi_request
            with self.subTest(model=model._meta.label):
                self.assertLess(self.client.get(self.url(model, "changelist")).status_code, 500)
                if model_admin.has_add_permission(request):
                    self.assertEqual(self.client.get(self.url(model, "add")).status_code, 200)
                obj = model._default_manager.order_by("pk").first()
                if obj is not None:
                    try:
                        url = self.url(model, "change", obj.pk)
                    except NoReverseMatch:
                        continue
                    self.assertIn(self.client.get(url).status_code, (200, 302, 403, 404))
