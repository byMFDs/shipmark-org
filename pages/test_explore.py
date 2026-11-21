"""Landing, explore (search, filters, sorts, hallmark rules), Open Graph tags."""
from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from projects.models import Project, Tag, Tool
from projects.tests import isolate_media, make_project, make_shot, make_user
from social.models import Like
from verification.domain import verification_for
from verification.models import DomainVerification, RepoLink, UptimeCheck

from .explore import PAGE_SIZE

EXPLORE = reverse("pages:explore")


class Facts:
    """Помічники, що створюють факти для кожної марки.

    Helpers that create the facts behind each hallmark."""

    # Додає чинний штамп володіння репозиторієм.
    def make_authored(self, project, **extra):
        values = {"repo_full_name": project.repo_full_name, "github_repo_id": project.pk,
                  "checked_at": timezone.now(), "is_owner": True}
        return RepoLink.objects.create(project=project, **{**values, **extra})

    # Додає підтверджений домен.
    def make_live(self, project, days_ago=0):
        row = verification_for(project, create=True)
        when = timezone.now() - timedelta(days=days_ago)
        row.status, row.verified_at, row.last_confirmed_at = DomainVerification.Status.VERIFIED, when, when
        row.save()

    # Готує успішні виміри для штампа Steady.
    def make_steady(self, project):
        now = timezone.now()
        UptimeCheck.objects.bulk_create(
            UptimeCheck(project=project, checked_at=now - timedelta(hours=3 * i + 1), ok=True) for i in range(40)
        )

    # Повертає імена проєктів у відповіді.
    def names(self, response):
        return [p.name for p in response.context["projects"]]


class LandingTests(Facts, TestCase):
    """Головна для гостя: герой, порожня база, справжні проєкти, приховані порожні секції, поведінка з акаунтом."""
    # Готує власника публічного проєкту.
    def setUp(self):
        isolate_media(self)
        self.ann = make_user("ann")

    # Звіряє призначення головної та доступні дії гостя.
    def test_signed_out_sees_what_it_is_for_whom_and_what_to_do(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("Proof-of-work portfolio for AI builders", html)
        self.assertIn("Proof of what you shipped with AI.", html)
        self.assertIn("Create your portfolio", html)
        self.assertIn("Browse builders", html)
        self.assertIn("We never get access to your code", html)
        for section in ("How it works", "What we check, and what we don", "Who it is for", "For builders",
                        "For people who hire", "Take your proof to GitHub", "Questions", "Less claim.", "More shipped."):
            with self.subTest(section=section):
                self.assertIn(section, html)
        self.assertEqual(html.count('class="faq__item"'), 6)
        self.assertIn("How proof works", html)

    # Перевіряє halo входу та один відблиск.
    def test_halo_on_sign_in_and_one_idle_shimmer(self):
        html = self.client.get("/").content.decode()
        self.assertEqual(html.count("btn--halo-idle"), 1)  # the hero's main action, the only ambient loop
        header_sign_in = html.split('class="site-header__actions"', 1)[1]
        self.assertIn("btn--halo", header_sign_in.split("</div>", 1)[0])
        login = self.client.get(reverse("account_login")).content.decode()
        self.assertNotIn("btn--halo-idle", login)

    # Перевіряє відсутність висновків про авторство коду.
    def test_no_code_authorship_claims(self):
        """We check repository ownership, not who wrote the code (en and uk)."""
        for lang, words in (("en", ("Authored", "wrote the code")), ("uk", ("Авторство", "написа"))):
            response = self.client.get("/", headers={"accept-language": lang})
            self.assertContains(response, f'lang="{lang}"')
            for word in words:
                self.assertNotContains(response, word)

    # Спрямовує авторизованого учасника до For You.
    def test_signed_in_goes_to_for_you(self):
        self.client.force_login(self.ann)
        self.assertRedirects(self.client.get("/"), reverse("social:feed"), fetch_redirect_response=False)

    # Звіряє підписаний приклад і приховані порожні секції.
    def test_empty_site_shows_the_labelled_example_and_hides_empty_sections(self):
        response = self.client.get("/")
        html = response.content.decode()
        self.assertIsNone(response.context["hero"])
        self.assertIn("proof-card--example", html)
        self.assertEqual(html.count(">Example</span>"), 2)  # the example card and the example README badge
        self.assertIn("Example project · real verification rules", html)
        self.assertIn("Example data only. Not a real user or project.", html)
        self.assertNotIn("Recently shipped", html)  # no real projects: the block is left out, not shown empty
        self.assertNotIn("/badge/ann", html)

    # Зберігає приклад героя без проєктів із доказами.
    def test_projects_without_marks_keep_the_example(self):
        for name in ("One", "Two", "Three"):
            make_project(self.ann, name=name)
        response = self.client.get("/")
        self.assertIsNone(response.context["hero"])
        self.assertContains(response, "proof-card--example")
        self.assertContains(response, "Shipped this week")  # three launches in the current week

    # Перевіряє картку героя з найбільшою кількістю штампів.
    def test_hero_is_the_real_project_with_the_most_marks(self):
        one = make_project(self.ann, name="One mark", repo_full_name="ann/one")
        self.make_authored(one)
        two = make_project(self.ann, name="Two marks", repo_full_name="ann/two", live_url="https://two.example.com/")
        self.make_authored(two)
        self.make_live(two)
        newer = make_project(self.ann, name="Newer, one mark", repo_full_name="ann/newer")
        self.make_authored(newer)
        response = self.client.get("/")
        self.assertEqual(response.context["hero"].name, "Two marks")
        html = response.content.decode()
        self.assertNotIn("proof-card--example", html)
        self.assertIn("Verified project", html)
        self.assertIn("two.example.com", html)
        visit = reverse("projects:visit_live", args=["ann", two.slug])
        self.assertIn(f'href="{visit}" target="_blank" rel="nofollow ugc noopener noreferrer"', html)
        self.assertIn(reverse("projects:badge_project", args=["ann", two.slug]), html)
        self.assertNotIn('class="stamp stamp--compact is-unearned"', html)

    # Відсіює чернетки, приховані й призупинені проєкти з героя.
    def test_hero_ignores_hidden_drafts_and_suspended_owners(self):
        for status in (Project.Status.DRAFT, Project.Status.HIDDEN):
            project = make_project(self.ann, name=f"Not public {status}", repo_full_name=f"ann/{status}", status=status)
            self.make_authored(project)
        banned = make_project(make_user("bad", is_suspended=True), name="Suspended one", repo_full_name="bad/x")
        self.make_authored(banned)
        self.assertIsNone(self.client.get("/").context["hero"])

    # Перевіряє тижневу добірку й запасний список на головній.
    def test_recent_needs_three_visible_projects(self):
        make_project(self.ann, name="Shown")
        make_project(self.ann, name="Draft one", status=Project.Status.DRAFT)
        make_project(self.ann, name="Hidden one", status=Project.Status.HIDDEN)
        make_project(make_user("bad", is_suspended=True), name="Suspended one")
        response = self.client.get("/")
        self.assertEqual(response.context["recent"], [])  # one visible project: the block is left out
        self.assertNotContains(response, "Recently shipped")
        make_project(self.ann, name="Second")
        make_project(self.ann, name="Third")
        response = self.client.get("/")
        self.assertEqual([p.name for p in response.context["recent"]], ["Third", "Second", "Shown"])
        self.assertContains(response, "Shipped this week")
        now = timezone.now()
        Project.objects.filter(owner=self.ann).update(launched_at=now - timedelta(days=8))
        self.assertContains(self.client.get("/"), "Recently shipped")
        for name in ("Fourth", "Fifth"):
            project = make_project(self.ann, name=name)
            Project.objects.filter(pk=project.pk).update(launched_at=now - timedelta(days=8))
        self.assertEqual(len(self.client.get("/").context["recent"]), 3)
        for name in ("Sixth", "Seventh"):
            project = make_project(self.ann, name=name)
            Project.objects.filter(pk=project.pk).update(launched_at=now - timedelta(days=8))
        self.assertEqual(len(self.client.get("/").context["recent"]), 6)

    # Звіряє числа в FAQ з правилами штампів.
    def test_faq_numbers_come_from_the_rules(self):
        html = self.client.get("/").content.decode()
        self.assertIn("at least 95% of checks to succeed over the last 30 days, with at least 40 checks", html)
        self.assertIn("confirmed for 35 days", html)

    # Перевіряє сталу кількість запитів за однакового складу секцій.
    def test_query_count_does_not_grow_with_projects(self):
        self.make_authored(make_project(self.ann, name="One", repo_full_name="ann/one"))
        for i in range(2):
            make_project(self.ann, name=f"Weekly {i}")
        self.client.get("/")
        with CaptureQueriesContext(connection) as few:
            self.client.get("/")
        for i in range(8):
            project = make_project(self.ann, name=f"More {i}", repo_full_name=f"ann/more-{i}")
            self.make_authored(project)
            make_shot(project)
        with CaptureQueriesContext(connection) as many:
            self.client.get("/")
        self.assertEqual(len(few), len(many))


class ExploreFilterTests(Facts, TestCase):
    """Фільтри Discover."""
    # Готує проєкти з різними тегами й інструментами.
    def setUp(self):
        self.ann = make_user("ann")
        self.webhooks = make_project(self.ann, name="Tallyhook")
        self.notes = make_project(self.ann, name="Quill")
        Project.objects.filter(pk=self.webhooks.pk).update(tagline="Replay webhooks without a tunnel")
        Project.objects.filter(pk=self.notes.pk).update(tagline="Notes for meetings")

    # Перевіряє лише опубліковані результати.
    def test_lists_published_only(self):
        make_project(self.ann, name="Draft one", status=Project.Status.DRAFT)
        make_project(self.ann, name="Hidden one", status=Project.Status.HIDDEN)
        make_project(make_user("bad", is_suspended=True), name="Suspended one")
        response = self.client.get(EXPLORE)
        self.assertEqual(sorted(self.names(response)), ["Quill", "Tallyhook"])
        self.assertEqual(response.context["total"], 2)

    # Шукає назву й слоган незалежно від регістру.
    def test_search_name_and_tagline_ignoring_case(self):
        self.assertEqual(self.names(self.client.get(EXPLORE, {"q": "tally"})), ["Tallyhook"])
        self.assertEqual(self.names(self.client.get(EXPLORE, {"q": "WEBHOOKS"})), ["Tallyhook"])
        self.assertEqual(self.names(self.client.get(EXPLORE, {"q": "  for   meetings "})), ["Quill"])
        self.assertContains(self.client.get(EXPLORE, {"q": "nothing like this"}), "No published projects match")

    # Перевіряє фільтри тегів та інструментів.
    def test_tag_and_tool_filters(self):
        tag = Tag.objects.create(name="devtools", slug="devtools")
        tool = Tool.objects.first()
        self.webhooks.tags.add(tag)
        self.notes.built_with.add(tool)
        self.assertEqual(self.names(self.client.get(EXPLORE, {"tag": "devtools"})), ["Tallyhook"])
        self.assertEqual(self.names(self.client.get(EXPLORE, {"tool": tool.slug})), ["Quill"])
        self.assertEqual(self.names(self.client.get(EXPLORE, {"tag": "devtools", "tool": tool.slug})), [])
        self.assertIn(tag, self.client.get(EXPLORE).context["tags"])

    # Відкидає невідомі значення фільтрів.
    def test_invalid_values_are_ignored(self):
        response = self.client.get(EXPLORE, {"sort": "drop table", "hallmark": "used", "page": "x", "q": "a" * 500})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["params"]["sort"], "newest")
        self.assertEqual(response.context["params"]["hallmark"], "")

    # Зберігає вибрані фільтри у формі.
    def test_filters_stay_in_the_form(self):
        response = self.client.get(EXPLORE, {"q": "tally", "hallmark": "live", "sort": "liked"})
        self.assertContains(response, 'value="tally"')
        self.assertContains(response, '<option value="live" selected>')
        self.assertContains(response, '<option value="liked" selected>')
        self.assertContains(response, "Clear filters")


class ExploreHallmarkTests(Facts, TestCase):
    """Фільтр і сортування за марками збігаються з compute_hallmarks.

    The filter and the sort must agree with compute_hallmarks, including the edge cases."""

    # Готує проєкти з різним набором штампів.
    def setUp(self):
        ann = make_user("ann")
        self.a = make_project(ann, name="Owned", repo_full_name="ann/owned")
        self.stale = make_project(ann, name="Stale", repo_full_name="ann/new-name")
        self.few = make_project(ann, name="Few commits", repo_full_name="bob/lib")
        self.live = make_project(ann, name="Live", live_url="https://live.example.com/")
        self.old = make_project(ann, name="Old live", live_url="https://old.example.com/")
        self.steady = make_project(ann, name="Steady", live_url="https://steady.example.com/",
                                   repo_full_name="ann/steady")
        make_project(ann, name="Nothing")
        self.make_authored(self.a)
        self.make_authored(self.stale, repo_full_name="ann/old-name")  # link left over from another repo
        self.make_authored(self.few, is_owner=False, user_commit_count=9)
        self.make_live(self.live)
        self.make_live(self.old, days_ago=40)  # not confirmed in 35 days
        self.make_authored(self.steady)
        self.make_live(self.steady)
        self.make_steady(self.steady)

    # Перевіряє фільтр Repo owner.
    def test_authored_filter(self):
        self.assertEqual(sorted(self.names(self.client.get(EXPLORE, {"hallmark": "authored"}))), ["Owned", "Steady"])

    # Перевіряє фільтр Domain verified.
    def test_live_filter(self):
        self.assertEqual(sorted(self.names(self.client.get(EXPLORE, {"hallmark": "live"}))), ["Live", "Steady"])

    # Перевіряє фільтр Steady.
    def test_steady_filter(self):
        response = self.client.get(EXPLORE, {"hallmark": "steady"})
        self.assertEqual(self.names(response), ["Steady"])
        self.assertEqual(response.context["total"], 1)

    # Перевіряє сортування за кількістю доказів.
    def test_most_proven_sort(self):
        names = self.names(self.client.get(EXPLORE, {"sort": "proven"}))
        self.assertEqual(names[0], "Steady")  # 3 marks
        self.assertEqual(set(names[1:3]), {"Owned", "Live"})  # 1 mark each, newest first
        self.assertEqual(names[1:3], ["Live", "Owned"])
        self.assertEqual(len(names), 7)

    # Поєднує пошук, фільтр штампа й сортування.
    def test_filter_with_search_and_sort(self):
        response = self.client.get(EXPLORE, {"hallmark": "live", "sort": "proven", "q": "live"})
        self.assertEqual(self.names(response), ["Live"])

    # Порівнює кількість SQL-запитів при різній кількості проєктів.
    def test_query_count_does_not_grow_with_projects(self):
        # Рахує запити для Explore за обраними фільтрами.
        def count():
            with CaptureQueriesContext(connection) as ctx:
                self.client.get(EXPLORE, {"sort": "proven", "hallmark": "authored"})
            return len(ctx)
        before = count()
        owner = make_user("cat")
        for i in range(6):
            project = make_project(owner, name=f"Extra {i}", repo_full_name=f"cat/r{i}")
            self.make_authored(project, github_repo_id=1000 + i)
        self.assertEqual(count(), before)


class ExploreSortAndPagesTests(Facts, TestCase):
    """Сортування й сторінки Discover."""
    # Готує автора для перевірки сторінок і порядку.
    def setUp(self):
        isolate_media(self)
        self.ann = make_user("ann")

    # Звіряє порядок найновіших проєктів.
    def test_newest_first(self):
        old = make_project(self.ann, name="Old")
        Project.objects.filter(pk=old.pk).update(launched_at=timezone.now() - timedelta(days=3))
        make_project(self.ann, name="New")
        self.assertEqual(self.names(self.client.get(EXPLORE)), ["New", "Old"])

    # Звіряє порядок за вподобаннями.
    def test_most_liked(self):
        quiet = make_project(self.ann, name="Quiet")
        loved = make_project(self.ann, name="Loved")
        Project.objects.filter(pk=loved.pk).update(launched_at=timezone.now() - timedelta(days=3))
        for name in ("b", "c"):
            Like.objects.create(user=make_user(name), project=loved)
        Like.objects.create(user=make_user("gone", is_suspended=True), project=quiet)  # does not count
        self.assertEqual(self.names(self.client.get(EXPLORE, {"sort": "liked"})), ["Loved", "Quiet"])

    # Перевіряє збереження фільтрів при пагінації.
    def test_pages_keep_the_filters(self):
        for i in range(PAGE_SIZE + 1):
            make_project(self.ann, name=f"Tool {i}")
        first = self.client.get(EXPLORE, {"q": "tool"})
        self.assertEqual(len(first.context["projects"]), PAGE_SIZE)
        self.assertContains(first, "?q=tool&amp;page=2")
        second = self.client.get(EXPLORE, {"q": "tool", "page": 2})
        self.assertEqual(len(second.context["projects"]), 1)
        self.assertContains(second, 'rel="prev"')
        self.assertEqual(self.client.get(EXPLORE, {"q": "tool", "page": 3}).status_code, 404)

    # Перевіряє пагінацію сортування за доказами.
    def test_proven_pages(self):
        for i in range(PAGE_SIZE + 2):
            make_project(self.ann, name=f"P {i}")
        second = self.client.get(EXPLORE, {"sort": "proven", "page": 2})
        self.assertEqual(len(second.context["projects"]), 2)
        self.assertFalse(second.context["has_next"])


class OpenGraphTests(TestCase):
    """Теги Open Graph."""
    # Готує профіль і проєкт для тесту Open Graph.
    def setUp(self):
        isolate_media(self)
        self.ann = make_user("ann", about="I build small tools.")
        self.project = make_project(self.ann)

    # Збирає Open Graph метатеги відповіді.
    def og(self, url, prop):
        html = self.client.get(url).content.decode()
        self.assertEqual(html.count(f'property="{prop}"'), 1, f"{url} {prop}")
        return html

    # Перевіряє єдиний набір тегів на кожній публічній сторінці.
    def test_every_public_page_has_one_set_of_tags(self):
        for url in ("/", EXPLORE, reverse("accounts:profile", args=["ann"]), self.project.get_absolute_url()):
            for prop in ("og:title", "og:description", "og:url", "og:type", "og:image"):
                self.og(url, prop)

    # Зображення поширення має власну адресу, незалежну від скриншотів.
    def test_project_og_uses_content_addressed_png(self):
        before = self.client.get(self.project.get_absolute_url()).context["share_image_url"]
        shot = make_shot(self.project)
        html = self.og(self.project.get_absolute_url(), "og:image")
        self.assertIn(f'<meta property="og:image" content="{before}">', html)
        self.assertIn('<meta property="og:image:width" content="1200">', html)
        self.assertNotIn(f'<meta property="og:image" content="{settings.SITE_URL}{shot.image.url}">', html)
        self.assertIn('<meta property="og:description" content="A tagline">', html)

    # Додає число перевірених проєктів до опису картки поширення.
    def test_profile_type_and_bio(self):
        html = self.og(reverse("accounts:profile", args=["ann"]), "og:type")
        self.assertIn('<meta property="og:type" content="profile">', html)
        self.assertIn('<meta property="og:description" content="I build small tools. · 0 verified projects">', html)


# Перевіряє пакетне завантаження спільної картки в результатах і добірці.
class ProjectCardQueriesTests(TestCase):
    # Порівнює кількість запитів Discover з двома і п'ятнадцятьма проєктами.
    def test_featured_and_results_use_fixed_query_count(self):
        tool = Tool.objects.get(name="Cursor")
        for index in range(15):
            owner = make_user(f"builder{index}")
            project = make_project(owner, f"Tool {index}", featured_at=timezone.now())
            project.built_with.add(tool)
            if index == 1:
                with CaptureQueriesContext(connection) as few:
                    response = self.client.get(EXPLORE)
                    self.assertContains(response, "Featured by the team")
                    self.assertEqual(len(response.context["projects"]), 2)
        with self.assertNumQueries(len(few)):
            response = self.client.get(EXPLORE)
            self.assertEqual(len(response.context["projects"]), 15)
            self.assertContains(response, "Cursor")
