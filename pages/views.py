"""General pages: landing, Discover, styleguide, content and legal pages."""
from datetime import timedelta

from django.conf import settings
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts import people
from accounts.shipweek import shipped_this_week
from community.flags import enabled as community_enabled
from config import branding
from config.site import absolute_url
from projects.badges import embed_snippets
from projects.models import Tag, Tool
from social.queries import project_rows, published_projects
from social.ranking import with_marks
from verification import domain as domains
from verification import uptime
from verification.uptime import Day, Summary

from . import design_tokens
from .content import load_page, split_sections
from .explore import HALLMARK_CHOICES, SORTS, ExploreForm, explore, tag_options

RECENT_ON_LANDING = 6
RECENT_MIN = 3  # fewer real projects than this: the "Recently shipped" block is left out, never shown half empty


EXAMPLE_CHECKS_PER_DAY = 96  # one check every 15 minutes
EXAMPLE_INCIDENT_DAY = 12


# Invented uptime data for the example on the landing page.
def example_uptime():
    """Invented uptime data for the example on the landing page.

    Example data for the illustrative project on the landing page only (it is labelled "Example data" there).
    Never used for a real project: real pages read UptimeCheck rows through uptime_summary().
    29 days with every check up and one day with a single failed check: 2,879 of 2,880, shown as 99.9% by the
    real rule (percent() rounds down to one decimal)."""
    days = [Day(None, total=EXAMPLE_CHECKS_PER_DAY, ok=EXAMPLE_CHECKS_PER_DAY) for _ in range(30)]
    days[EXAMPLE_INCIDENT_DAY] = Day(None, total=EXAMPLE_CHECKS_PER_DAY, ok=EXAMPLE_CHECKS_PER_DAY - 1)
    return Summary(ok=sum(d.ok for d in days), total=sum(d.total for d in days), last_checked_at=None, days=days)


# Bars of the landing example: state from the data, height is a visual rhythm.
def example_bars(summary):
    """Bars of the landing example: state from the data, height is a visual rhythm.

    The landing example only (pages/_example_uptime.html), drawn after the reference in docs/details: the colour
    is the day's real state in the example data (solid: every check up, striped: some checks failed); the height is
    a fixed rhythm (two full, one shorter) with the incident day lowest. The heights are not presented as
    numbers anywhere: no tooltips, no axis. Real project pages keep projects/_uptime_bars.html, where the height
    is the day's uptime."""
    bars = []
    for index, day in enumerate(summary.days):
        if day.state != "up":
            size = "low"
        else:
            size = "short" if index % 3 == 2 else "full"
        bars.append({"state": day.state, "size": size})
    return bars


# Pick a published project for the hero by editorial choice and valid stamps.
def hero_project(user, now=None):
    """Prefer an editorially chosen project with a valid stamp."""
    now = now or timezone.now()
    public = published_projects()
    evidence = uptime.with_uptime(
        public.select_related("repo_link").prefetch_related("domain_verifications"), now,
    )
    rows = with_marks(evidence, now).filter(marks__gte=1).annotate(event_at=Coalesce("launched_at", "created_at"))
    featured = rows.filter(featured_at__isnull=False).order_by("-featured_at", "-pk")
    best = next((project for project in featured.iterator(chunk_size=32) if project.hallmarks.earned_count), None)
    if best is None:
        candidates = rows.order_by("-marks", "-event_at", "-pk")
        for project in candidates.iterator(chunk_size=32):
            # The SQL estimate is an upper bound. Keep the stronger exact result.
            score = project.hallmarks.earned_count
            if score and (best is None or score > best.hallmarks.earned_count):
                best = project
            if best and best.hallmarks.earned_count >= project.marks:
                break
    return project_rows(public, user).filter(pk=best.pk).first() if best else None


# Verified facts for the hero card: repository, domain, uptime (only what is confirmed).
def hero_facts(project):
    """Verified facts for the hero card: repository, domain, uptime (only what is confirmed).

    What the hero card lists under "Checked, not self-reported": the repository while Repo owner holds, the domain
    while Domain verified holds, and the 30-day uptime once there are checks (from the with_uptime annotations)."""
    marks = project.hallmarks
    link = getattr(project, "repo_link", None)
    total = getattr(project, "uptime_total", 0)
    return {
        "repo": link.repo_full_name if marks["authored"].earned and link else "",
        "domain": domains.host_from_url(project.live_url) if marks["live"].earned else "",
        "uptime": uptime.percent(project.uptime_ok, total) if total else None,
    }


# An example Markdown line for a README when there is no real project with marks yet (labelled "Example").
def example_badge():
    """An example Markdown line for a README when there is no real project with marks yet (labelled "Example")."""
    return {"markdown": f"[![{branding.SITE_NAME}: your project]({absolute_url('/badge/you/your-project.svg')})]"
                        f"({absolute_url('/u/you/your-project/')})"}


# Check rule numbers from the code (mark criteria and the home page FAQ), so the text never drifts from proof.py.
def proof_numbers():
    """Check rule numbers from the code (mark criteria and the home page FAQ), so the text never drifts from proof.py."""
    return {
        "steady_percent": uptime.STEADY_MIN_PERCENT,
        "steady_checks": uptime.STEADY_MIN_CHECKS,
        "window_days": uptime.WINDOW_DAYS,
        "reverify_days": domains.REVERIFY_AFTER.days,
        "live_days": domains.LIVE_MAX_AGE.days,
    }


# Home page for guests; a signed-in person goes straight to For You.
def landing(request):
    """Home page for guests; a signed-in person goes straight to For You.

    Signed-out visitors only: people with an account go straight to their feed (/feed/, "For You").
    Shows the current week of launches and updates, with a recent-project fallback when there are fewer than three."""
    if request.user.is_authenticated:
        return redirect("social:feed")
    hero = hero_project(request.user)
    week, recent = shipped_this_week(request.user, timezone.now(), RECENT_ON_LANDING)
    if len(recent) < RECENT_MIN:
        week = None
        recent = list(project_rows(published_projects(), request.user).order_by("-event_at", "-pk")[:RECENT_ON_LANDING])
        recent = recent[: len(recent) // 3 * 3]
    summary = example_uptime()
    return render(request, "pages/landing.html", {
        "hero": hero,
        "hero_facts": hero_facts(hero) if hero else None,
        "badge": embed_snippets(hero.owner, hero) if hero else example_badge(),
        "recent": recent,
        "ship_week": week,
        "numbers": proof_numbers(),
        "github_configured": settings.GITHUB_OAUTH_CONFIGURED,
        "builders_url": reverse("pages:builders"),
        "example_uptime": summary, "example_bars": example_bars(summary),
    })


# Discover with the Projects and People tabs.
def explore_view(request):
    """Open projects or the Builders directory at the compatible URL."""
    if request.GET.get("tab") in ("people", "builders"):
        return people_view(request)
    params = ExploreForm(request.GET).values()
    result = explore(params, request.user)
    filter_count = sum(bool(params[k]) for k in ("tag", "tool", "hallmark")) + (params["sort"] != "newest")
    if params["page"] > 1 and not result["projects"]:
        raise Http404  # past the last page
    return render(request, "pages/explore.html", {
        **result,
        "tab": "projects",
        "params": params,
        "prev_page": params["page"] - 1 if params["page"] > 2 else None,  # page 1 has no "page" parameter
        "next_page": params["page"] + 1,
        "filtered": any(params[k] for k in ("q", "tag", "tool", "hallmark")),
        "filter_count": filter_count,
        "featured": project_rows(published_projects(), request.user).filter(featured_at__isnull=False)
                    .order_by("-featured_at", "-pk")[:3] if params["page"] == 1 else [],
        "tags": tag_options(params["tag"]),
        "tools": Tool.objects.all(),
        "hallmarks": HALLMARK_CHOICES,
        "sorts": SORTS,
    })


MAX_PEOPLE_PAGE = 50


# Discover → People: search by username.
def people_view(request):
    """Show the shared directory with search, filters and pages."""
    query = people.clean_query(request.GET.get("q", ""))
    filters = people.clean_filters(request.GET)
    try:
        page = max(int(request.GET.get("page", 1)), 1)
        if query:
            page = min(page, MAX_PEOPLE_PAGE)
    except ValueError:
        page = 1
    problem = people.query_problem(query) if query else ""
    limited = bool(query and not problem and people.search_limited(request))
    results, has_next = ([], False) if limited or problem else people.directory(query, filters, page, request.user)
    if page > 1 and not results and not limited and not problem:
        raise Http404
    active_filters = sum(bool(filters[key]) for key in ("hire", "status", "specialization", "skill", "verified"))
    return render(request, "pages/explore.html", {
        "tab": "people", "q": query, "query": query, "filters": filters, "active_filters": active_filters,
        "problem": problem, "limited": limited, "results": results, "page": page,
        "has_next": has_next and (not query or page < MAX_PEOPLE_PAGE),
        "prev_page": page - 1 if page > 2 else None, "next_page": page + 1,
        "builder_statuses": people.User.Status.choices,
        "builder_specializations": people.User.Specialization.choices,
        "skill_options": Tag.objects.filter(skilled_users__in=people.searchable_people().order_by())
        .order_by("name").distinct()[:150],
    }, status=429 if limited else 200)


# Shown on the styleguide: (token, what it is for). The values are read from static/css/tokens.css
# (pages/design_tokens.py), so the page can never show a stale colour.
STYLEGUIDE_TOKENS = [
    ("paper", "Page background"),
    ("surface", "Cards, records, panels"),
    ("raised", "Menus, popovers, toasts (with a shadow)"),
    ("field", "Inputs, selects, code values"),
    ("text", "Text"),
    ("muted", "Secondary text"),
    ("line", "Hairlines, dividers, card frames"),
    ("line-strong", "Edges of controls (3:1)"),
    ("accent", "The one primary action, focus ring"),
    ("accent-text", "Eyebrows, small accents"),
    ("proof-bg", "Earned marks, stamps, proof notes"),
    ("proof", "Text on proof"),
    ("proof-edge", "The one thin edge of an earned stamp (3:1)"),
    ("signal", "Uptime, \"up\" states"),
    ("band-bg", "Dark statement strips"),
    ("danger", "Errors, destructive actions"),
]


# Every component in both themes (DEBUG only).
def styleguide(request):
    """Every component in both themes (DEBUG only).

    Every component in both themes. Development only: 404 when DEBUG is off."""
    if not settings.DEBUG:
        raise Http404

    values = design_tokens.theme_tokens()
    tokens = [{"name": name, "light": values["light"].get(name, ""), "dark": values["dark"].get(name, ""), "use": use}
              for name, use in STYLEGUIDE_TOKENS]
    now = timezone.now()
    demo_marks = [
        {"kind": "official", "glyph": "badge-official", "label": "Verified account", "since": "Verified since 3 Nov 2026"},
        {"kind": "moderator", "glyph": "badge-moderator", "label": "Moderator", "since": "Verified since 5 Nov 2026"},
    ]
    return render(request, "pages/styleguide.html", {
        "themes": ["light", "dark"], "tokens": tokens, "example_uptime": example_uptime(), "demo_marks": demo_marks,
        "sample_earned": now - timedelta(days=41), "sample_confirmed": now - timedelta(days=2),
    })


# A Markdown page by slug, or 404.
def content_page(request, slug):
    """A Markdown page by slug, or 404."""
    page = load_page(slug, link_community_rules=slug != "terms" or community_enabled())
    if page is None:
        raise Http404
    return render(request, "pages/content_page.html", {"page": page})


# How proof works: contents at the top and a full stamp next to each mark's section.
def how_proof_works(request):
    """How proof works: contents at the top and a full stamp next to each mark's section.

    The text is content/<lang>/how-proof-works.md, as before (editing the file changes the page). The page splits it
    at its "## Title {#anchor}" headings: a table of contents is built from them, and the sections whose anchor is a
    hallmark id (authored, live, steady) open with that hallmark's full stamp."""
    page = load_page("how-proof-works")
    if page is None:
        raise Http404
    intro, sections = split_sections(page["html"])
    for section in sections:
        section["hallmark"] = section["id"] if section["id"] in HALLMARK_IDS else ""
    return render(request, "pages/how_proof_works.html", {"page": page, "intro": intro, "sections": sections})


HALLMARK_IDS = ("authored", "live", "steady")
LEGAL_PAGES = ("privacy", "terms", "cookies")


# Legal pages: privacy, terms, cookies.
def legal_page(request, slug):
    """Legal pages: privacy, terms, cookies.

    /legal/privacy/, /legal/terms/, /legal/cookies/. Only these: other content pages have their own URLs."""
    if slug not in LEGAL_PAGES:
        raise Http404
    return content_page(request, slug)
