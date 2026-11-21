"""Мапа сайту sitemap.xml: лише публічні сторінки, адреси з SITE_URL.

sitemap.xml for search engines (django.contrib.sitemaps). Only pages anyone may open and that are worth indexing.

Included: home, about, how proof works, legal pages, news (index and articles), published projects of visible
owners, profiles of visible people who have at least one published project (a profile without one is noindex, so
it is not listed), and community threads only while the community is on (community.flags.enabled()).
Never listed: drafts, hidden or removed projects, suspended or banned people, the system account, inactive
accounts, demo accounts of seed_community, settings, sign-in, search results, error pages.
URLs always use SITE_URL (config/site.py), never the Host of the request.
"""
from types import SimpleNamespace
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.db.models import Max, Q
from django.urls import reverse

from accounts.models import User
from config.languages import document_alternates
from community import flags as community_flags
from accounts.people import DEMO_DOMAIN, DEMO_PREFIX
from moderation.visibility import visible_users
from news.models import NewsPost
from social.queries import published_projects


def not_demo(prefix=""):
    """Q для рядків, чий автор не демо-акаунт seed_community. prefix — шлях до користувача ("owner__")."""
    return ~Q(**{f"{prefix}username__startswith": DEMO_PREFIX, f"{prefix}email__endswith": DEMO_DOMAIN})


def real_people(queryset):
    """Люди, яких можна показувати публічно: активні, не призупинені, не забанені, не системні й не демо."""
    return (visible_users(queryset.filter(is_active=True)).exclude(is_system_account=True)
            .filter(not_demo()))


class CanonicalSitemap(Sitemap):
    """Базовий клас: адреси з SITE_URL, а не з Host запиту."""
    protocol = None  # taken from SITE_URL

    # Будує абсолютні адреси з канонічного домену.
    def get_urls(self, page=1, site=None, protocol=None):
        parts = urlsplit(settings.SITE_URL)
        urls = super().get_urls(page=page, site=SimpleNamespace(domain=parts.netloc), protocol=parts.scheme)
        for entry in urls:
            entry["alternates"] = document_alternates(urlsplit(entry["location"]).path)
        return urls


class StaticSitemap(CanonicalSitemap):
    """Головна, про сайт, як працюють докази, юридичні сторінки й список новин."""
    changefreq = "monthly"

    # Вибирає постійні публічні сторінки й новини, якщо вони є.
    def items(self):
        names = [("pages:landing", None, 1.0), ("pages:about", None, 0.5), ("pages:how_proof_works", None, 0.7)]
        names += [("pages:legal", [slug], 0.3) for slug in ("privacy", "terms", "cookies")]
        if NewsPost.objects.published().exists():
            names.append(("news:list", None, 0.5))
        return names

    # Перетворює ім’я маршруту й аргументи на шлях.
    def location(self, item):
        name, args, _priority = item
        return reverse(name, args=args)

    # Читає пріоритет зі списку сторінок.
    def priority(self, item):
        return item[2]


class NewsSitemap(CanonicalSitemap):
    """Опубліковані новини."""
    changefreq = "monthly"
    priority = 0.5

    # Вибирає опубліковані новини від найновішої.
    def items(self):
        return NewsPost.objects.published().order_by("-published_at")

    # Повертає час останнього редагування новини.
    def lastmod(self, item):
        return item.updated_at


class ProjectSitemap(CanonicalSitemap):
    """Опубліковані проєкти видимих власників."""
    changefreq = "weekly"
    priority = 0.8

    # Вибирає публічні проєкти справжніх видимих акаунтів.
    def items(self):
        return (published_projects().filter(owner__is_active=True).exclude(owner__is_system_account=True)
                .filter(not_demo("owner__")).select_related("owner").order_by("-updated_at", "-pk"))

    # Повертає час останньої зміни проєкту.
    def lastmod(self, item):
        return item.updated_at


class ProfileSitemap(CanonicalSitemap):
    """Профілі людей, які мають хоча б один опублікований проєкт."""
    changefreq = "weekly"
    priority = 0.6

    # Вибирає видимі профілі з опублікованими проєктами.
    def items(self):
        published = Q(projects__status="published")
        return (real_people(User.objects.all()).filter(published)
                .annotate(latest=Max("projects__updated_at", filter=published))
                .order_by("-latest", "pk"))

    # Складає адресу канонічного профілю.
    def location(self, item):
        return reverse("accounts:profile", args=[item.username])

    # Використовує час найсвіжішого оновлення публічного проєкту.
    def lastmod(self, item):
        return item.latest


class ThreadSitemap(CanonicalSitemap):
    """Публічні гілки спільноти; порожній, поки спільноту вимкнено (community.flags.enabled())."""
    changefreq = "daily"
    priority = 0.4

    # Додає публічні теми, коли спільнота доступна.
    def items(self):
        if not community_flags.enabled():
            return []
        from community.models import Thread
        return (Thread.objects.public().filter(author__isnull=False).filter(not_demo("author__"))
                .select_related("board").order_by("-last_activity_at", "-pk"))

    # Повертає час останньої активності в темі.
    def lastmod(self, item):
        return item.last_activity_at


SITEMAPS = {
    "pages": StaticSitemap,
    "news": NewsSitemap,
    "projects": ProjectSitemap,
    "profiles": ProfileSitemap,
    "threads": ThreadSitemap,
}
