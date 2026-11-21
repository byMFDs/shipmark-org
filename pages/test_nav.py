"""Навігація шапки: пункти For You, Discover, News, Community і підсвітка поточного розділу на вкладених сторінках."""
import re
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from community.models import Board
from news.models import NewsPost
from projects.tests import make_user
from social.views import next_steps


def current_links(html):
    """Підписи пунктів навігації з aria-current="page" (у відкритій панелі й у меню телефону)."""
    return re.findall(r'class="site-nav__link"[^>]*aria-current="page">([^<]+)<', html)


@override_settings(COMMUNITY_ENABLED=True)
class HeaderNavTests(TestCase):
    """Поточний пункт навігації світиться і на вкладених сторінках розділу."""

    # Готує сторінки й ролі для навігації.
    def setUp(self):
        self.post = NewsPost.objects.create(title="Hello", slug="hello", body="x",
                                            published_at=timezone.now() - timedelta(hours=1))

    # Перевіряє одну активну вкладку на адресі.
    def assert_current(self, url, label):
        html = self.client.get(url).content.decode()
        self.assertEqual(set(current_links(html)), {label}, url)

    # Звіряє підсвітку секцій і вкладених сторінок.
    def test_each_section_and_its_nested_pages(self):
        self.assert_current("/feed/", "For You")
        self.assert_current("/feed/?tab=news", "For You")
        self.assert_current("/explore/", "Discover")
        self.assert_current("/explore/?tab=people", "Discover")
        self.assert_current("/news/", "News")
        self.assert_current(self.post.get_absolute_url(), "News")
        self.assert_current("/community/", "Community")
        board = Board.objects.first()
        self.assert_current(f"/community/b/{board.slug}/", "Community")
        self.assert_current("/community/rules/", "Community")

    # Перевіряє відсутність підсвітки поза секціями.
    def test_pages_outside_the_sections_light_nothing(self):
        for url in ("/", "/how-proof-works/", "/about/", "/legal/privacy/"):
            with self.subTest(url=url):
                self.assertEqual(current_links(self.client.get(url).content.decode()), [])

    # Звіряє порядок чотирьох пунктів.
    def test_four_items_in_order(self):
        html = self.client.get("/explore/").content.decode()
        nav = html.split('class="site-nav"', 1)[1].split("</nav>", 1)[0]
        self.assertEqual(re.findall(r'class="site-nav__link"[^>]*>([^<]+)<', nav),
                         ["For You", "Discover", "News", "Community"])

    # Перевіряє пункт Community за прапорцем.
    @override_settings(COMMUNITY_ENABLED=False)
    def test_community_item_only_while_on(self):
        html = self.client.get("/explore/").content.decode()
        nav = html.split('class="site-nav"', 1)[1].split("</nav>", 1)[0]
        self.assertNotIn("Community", nav)

    # Звіряє назву For You.
    def test_for_you_title_is_for_you(self):
        html = self.client.get("/feed/").content.decode()
        self.assertIn("<title>For You · Shipmark</title>", html)
        self.assertNotIn("For You Page", html)


class NextStepsTests(TestCase):
    """Перший вхід: над стрічкою For You — «Add your first project» і «Complete your profile», доки не зроблено."""

    # Перевіряє два початкові кроки нового учасника.
    def test_new_member_sees_both_steps(self):
        sam = make_user("sam")
        self.assertEqual(next_steps(sam), ["project", "profile"])
        self.client.force_login(sam)
        html = self.client.get("/feed/").content.decode()
        self.assertIn("Next steps", html)
        self.assertIn("Add your first project", html)
        self.assertIn("Complete your profile", html)
        self.assertIn('href="/new/"', html)
        self.assertIn('href="/settings/"', html)

    # Приховує виконані кроки.
    def test_steps_go_away_when_done(self):
        from projects.tests import make_project

        sam = make_user("sam", headline="Ships small tools")
        make_project(sam, name="Draft", status="draft")  # a started project counts
        self.assertEqual(next_steps(sam), [])
        self.client.force_login(sam)
        self.assertNotContains(self.client.get("/feed/"), "Next steps")

    # Звіряє видимість підказок лише на першій сторінці учасника.
    def test_only_on_the_first_page_of_for_you_and_never_for_visitors(self):
        self.assertNotContains(self.client.get("/feed/"), "Next steps")
        self.client.force_login(make_user("sam"))
        self.assertNotContains(self.client.get("/feed/?tab=news"), "Next steps")
        self.assertNotContains(self.client.get("/feed/?tab=following"), "Next steps")
