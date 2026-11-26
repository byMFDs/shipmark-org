"""The sitemap.xml site map: public pages only, addresses from SITE_URL.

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
from billing import flags as billing_flags
from config.languages import document_alternates
from community import flags as community_flags
from accounts.people import DEMO_DOMAIN, DEMO_PREFIX
from moderation.visibility import visible_users
from news.models import NewsPost
from social.queries import published_projects


def not_demo(prefix=""):
    """Q for rows whose author is not a seed_community demo account. prefix is the path to the user ("owner__")."""
    return ~Q(**{f"{prefix}username__startswith": DEMO_PREFIX, f"{prefix}email__endswith": DEMO_DOMAIN})


def real_people(queryset):
    """People who may be shown publicly: active, not suspended, not banned, not system and not demo."""
    return (visible_users(queryset.filter(is_active=True)).exclude(is_system_account=True)
            .filter(not_demo()))


class CanonicalSitemap(Sitemap):
    """Base class: addresses from SITE_URL, not from the request's Host."""
    protocol = None  # taken from SITE_URL

    # Build absolute addresses from the canonical domain.
    def get_urls(self, page=1, site=None, protocol=None):
        parts = urlsplit(settings.SITE_URL)
        urls = super().get_urls(page=page, site=SimpleNamespace(domain=parts.netloc), protocol=parts.scheme)
        for entry in urls:
            entry["alternates"] = document_alternates(urlsplit(entry["location"]).path)
        return urls


class StaticSitemap(CanonicalSitemap):
    """Home, about, how proof works, legal pages and the news list."""
    changefreq = "monthly"

    # Pick the permanent public pages, plus news if there is any.
    def items(self):
        names = [("pages:landing", None, 1.0), ("pages:explore", None, 0.8), ("pages:builders", None, 0.6),
                 ("pages:about", None, 0.5), ("pages:how_proof_works", None, 0.7)]
        names += [("pages:legal", [slug], 0.3) for slug in ("privacy", "terms", "cookies")]
        if billing_flags.enabled():
            names.append(("billing:pricing", None, 0.4))
        if NewsPost.objects.published().exists():
            names.append(("news:list", None, 0.5))
        return names

    # Turn a route name and its arguments into a path.
    def location(self, item):
        name, args, _priority = item
        return reverse(name, args=args)

    # Read the priority from the page list.
    def priority(self, item):
        return item[2]


class NewsSitemap(CanonicalSitemap):
    """Published news."""
    changefreq = "monthly"
    priority = 0.5

    # Pick published news, newest first.
    def items(self):
        return NewsPost.objects.published().order_by("-published_at")

    # Return the time a news post was last edited.
    def lastmod(self, item):
        return item.updated_at


class ProjectSitemap(CanonicalSitemap):
    """Published projects of visible owners."""
    changefreq = "weekly"
    priority = 0.8

    # Pick public projects of real, visible accounts.
    def items(self):
        return (published_projects().filter(owner__is_active=True).exclude(owner__is_system_account=True)
                .filter(not_demo("owner__")).select_related("owner").order_by("-updated_at", "-pk"))

    # Return the time a project last changed.
    def lastmod(self, item):
        return item.updated_at


class ProfileSitemap(CanonicalSitemap):
    """Profiles of people who have at least one published project."""
    changefreq = "weekly"
    priority = 0.6

    # Pick visible profiles with published projects.
    def items(self):
        published = Q(projects__status="published")
        return (real_people(User.objects.all()).filter(published)
                .annotate(latest=Max("projects__updated_at", filter=published))
                .order_by("-latest", "pk"))

    # Build the canonical profile address.
    def location(self, item):
        return reverse("accounts:profile", args=[item.username])

    # Use the time of the newest public project update.
    def lastmod(self, item):
        return item.latest


class ThreadSitemap(CanonicalSitemap):
    """Public community threads; empty while the community is off (community.flags.enabled())."""
    changefreq = "daily"
    priority = 0.4

    # Add public threads when the community is available.
    def items(self):
        if not community_flags.enabled():
            return []
        from community.models import Thread
        return (Thread.objects.public().filter(author__isnull=False).filter(not_demo("author__"))
                .select_related("board").order_by("-last_activity_at", "-pk"))

    # Return the time of the last activity in a thread.
    def lastmod(self, item):
        return item.last_activity_at


SITEMAPS = {
    "pages": StaticSitemap,
    "news": NewsSitemap,
    "projects": ProjectSitemap,
    "profiles": ProfileSitemap,
    "threads": ThreadSitemap,
}
