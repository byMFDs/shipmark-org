"""SEO: robots.txt, sitemap.xml, JSON-LD and noindex headers.

Search engine helpers. Nothing here ranks a page: it only tells crawlers what is public, what is not, and what
each public page is.

- robots.txt (`robots_txt`) and sitemap.xml (`sitemap_xml`, built by pages/sitemaps.py) live at the root.
- JSON-LD builders: Organization and WebSite (home), BreadcrumbList (project and profile pages).
- The `X-Robots-Tag: noindex` header for private and utility pages lives in config/robots.py (middleware).
"""
import json
from urllib.parse import urlsplit

from django.contrib.sitemaps.views import x_robots_tag
from django.http import HttpResponse
from django.template.response import TemplateResponse
from django.templatetags.static import static
from django.utils.html import escape
from django.views.decorators.cache import cache_control

from community import flags as community_flags
from config import branding
from config.robots import COMMUNITY_DISALLOW, ROBOTS_DISALLOW
from config.site import absolute_url

from .sitemaps import SITEMAPS

MAX_SITEMAP_URLS = 50_000  # the sitemaps protocol limit for one file


def robots_txt(request):
    """/robots.txt: public pages allowed, service pages not, with a link to the sitemap."""
    lines = ["User-agent: *", "Allow: /"]
    lines += [f"Disallow: {path}" for path in ROBOTS_DISALLOW]
    if community_flags.enabled():
        lines += [f"Disallow: {path}" for path in COMMUNITY_DISALLOW]
    lines += ["", f"Sitemap: {absolute_url('/sitemap.xml')}", ""]
    response = HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")
    response["Cache-Control"] = "public, no-cache"
    return response


@x_robots_tag
@cache_control(public=True, no_cache=True)
def sitemap_xml(request):
    """/sitemap.xml: every public page in one file (up to 50,000 addresses)."""
    urls = []
    for sitemap_class in SITEMAPS.values():
        urls.extend(sitemap_class().get_urls())
    return TemplateResponse(request, "sitemap.xml", {"urlset": urls[:MAX_SITEMAP_URLS]}, content_type="application/xml")


# ---------- JSON-LD ----------

def json_ld(data):
    """JSON for <script type="application/ld+json"> without characters that could close the tag.

    Serialized so the text can never contain "</script>" or HTML (same escaping as Django's json_script)."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003C").replace(">", "\\u003E").replace("&", "\\u0026")


def organization_ld():
    """Organization data: name, address, logo; sameAs only if there are links."""
    data = {
        "@type": "Organization",
        "name": branding.SITE_NAME,
        "url": absolute_url("/"),
        "logo": absolute_url(static(branding.APPLE_TOUCH_ICON)),
    }
    same_as = [url for url in getattr(branding, "SOCIAL_LINKS", {}).values() if str(url).startswith(("http://", "https://"))]
    if same_as:
        data["sameAs"] = same_as
    return data


def website_ld():
    """WebSite data: name and address. No SearchAction: search pages are closed in robots.txt."""
    return {"@type": "WebSite", "name": branding.SITE_NAME, "url": absolute_url("/")}


def home_graph():
    """Organization and WebSite in one @graph for the home page."""
    return {"@context": "https://schema.org", "@graph": [organization_ld(), website_ld()]}


def breadcrumb_ld(crumbs):
    """BreadcrumbList from a list of (name, path). The first item is the home page."""
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": str(name), "item": absolute_url(path)}
            for i, (name, path) in enumerate(crumbs, start=1)
        ],
    }


def person_ld(person, path):
    """ProfilePage whose main entity is the Person: display name, username, profile address, headline if any."""
    data = {
        "@type": "Person",
        "name": person.display_name or person.username,
        "alternateName": f"@{person.username}",
        "url": absolute_url(path),
    }
    if getattr(person, "headline", ""):
        data["description"] = person.headline
    return {"@context": "https://schema.org", "@type": "ProfilePage", "url": absolute_url(path), "mainEntity": data}


def project_ld(project, path, owner_path, mark_labels):
    """CreativeWork for a public project: name, tagline, author, live site and the marks it holds today."""
    owner = project.owner
    data = {
        "@context": "https://schema.org",
        "@type": "CreativeWork",
        "name": project.name,
        "description": project.tagline,
        "url": absolute_url(path),
        "author": {"@type": "Person", "name": owner.display_name or owner.username, "url": absolute_url(owner_path)},
    }
    if project.safe_live_url:
        data["sameAs"] = [project.safe_live_url]
    if mark_labels:
        data["keywords"] = [str(label) for label in mark_labels]
    return data


def project_description(project, mark_labels):
    """A meta description for a project page: its tagline, who built it, and the marks it holds (when any)."""
    from django.utils.translation import gettext

    owner = project.owner.display_name or project.owner.username
    tagline = project.tagline.strip()
    if tagline and not tagline.endswith((".", "!", "?", "…")):
        tagline += "."
    text = gettext("%(tagline)s A project by %(name)s on %(site)s.") % {
        "tagline": tagline, "name": owner, "site": branding.SITE_NAME}
    if mark_labels:
        text += " " + gettext("Checked marks: %(marks)s.") % {"marks": ", ".join(str(label) for label in mark_labels)}
    return text if len(text) <= 160 else text[:157].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"
