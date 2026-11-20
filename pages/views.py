"""Загальні сторінки: лендинг, Discover, styleguide, контент і юридичні сторінки."""
from datetime import timedelta

from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone

from accounts import people
from projects.models import Tool
from projects.proof import RULES
from social.queries import project_rows, published_projects
from verification.uptime import Day, Summary

from . import design_tokens
from .content import load_page
from .explore import HALLMARK_CHOICES, SORTS, ExploreForm, explore, tag_options

RECENT_ON_LANDING = 6


EXAMPLE_CHECKS_PER_DAY = 96  # one check every 15 minutes
EXAMPLE_INCIDENT_DAY = 12


def example_uptime():
    """Вигадані дані аптайму для прикладу на лендингу.

    Example data for the illustrative project on the landing page only (it is labelled "Example data" there).
    Never used for a real project: real pages read UptimeCheck rows through uptime_summary().
    29 days with every check up and one day with a single failed check: 2,879 of 2,880, shown as 99.9% by the
    real rule (percent() rounds down to one decimal)."""
    days = [Day(None, total=EXAMPLE_CHECKS_PER_DAY, ok=EXAMPLE_CHECKS_PER_DAY) for _ in range(30)]
    days[EXAMPLE_INCIDENT_DAY] = Day(None, total=EXAMPLE_CHECKS_PER_DAY, ok=EXAMPLE_CHECKS_PER_DAY - 1)
    return Summary(ok=sum(d.ok for d in days), total=sum(d.total for d in days), last_checked_at=None, days=days)


def example_bars(summary):
    """Стовпчики прикладу на лендингу: стан із даних, висота — візуальний ритм.

    The landing example only (pages/_example_uptime.html), drawn after the reference in docs/details: the colour
    is the day's real state in the example data (lime: every check up, teal: some checks failed); the height is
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


def landing(request):
    """Лендинг для гостей; з акаунтом — одразу в стрічку.

    Signed-out visitors only: people with an account go straight to their feed."""
    if request.user.is_authenticated:
        return redirect("social:feed")
    recent = list(project_rows(published_projects(), request.user).order_by("-event_at", "-pk")[:RECENT_ON_LANDING])
    proof = [{"kind": kind, "rule": RULES[kind]} for kind in ("authored", "live", "steady")]
    summary = example_uptime()
    return render(request, "pages/landing.html", {
        "recent": recent, "proof": proof, "github_configured": settings.GITHUB_OAUTH_CONFIGURED,
        "example_uptime": summary, "example_bars": example_bars(summary),
    })


def explore_view(request):
    """Discover з вкладками Projects і People.

    Discover: two tabs on one page. Projects (default, unchanged) and People (?tab=people)."""
    if request.GET.get("tab") == "people":
        return people_view(request)
    params = ExploreForm(request.GET).values()
    result = explore(params, request.user)
    if params["page"] > 1 and not result["projects"]:
        raise Http404  # past the last page
    return render(request, "pages/explore.html", {
        **result,
        "tab": "projects",
        "params": params,
        "prev_page": params["page"] - 1 if params["page"] > 2 else None,  # page 1 has no "page" parameter
        "next_page": params["page"] + 1,
        "filtered": any(params[k] for k in ("q", "tag", "tool", "hallmark")),
        "tags": tag_options(params["tag"]),
        "tools": Tool.objects.all(),
        "hallmarks": HALLMARK_CHOICES,
        "sorts": SORTS,
    })


MAX_PEOPLE_PAGE = 50


def people_view(request):
    """Discover → People: пошук за іменем користувача.

    Discover → People: username search (accounts/people.py has the rules)."""
    raw = request.GET.get("q", "")
    query = people.clean_query(raw)
    try:
        page = min(max(int(request.GET.get("page", 1)), 1), MAX_PEOPLE_PAGE)
    except ValueError:
        page = 1
    context = {"tab": "people", "q": raw.strip()[:100], "query": query, "page": page, "results": [],
               "has_next": False, "problem": people.query_problem(query) if query else "", "limited": False,
               "min_length": people.MIN_LENGTH}
    status = 200
    if query and not context["problem"]:
        if people.search_limited(request):
            context["limited"], status = True, 429
        else:
            results, has_next = people.search(query, page)
            if page > 1 and not results:
                raise Http404  # past the last page
            context.update(results=people.attach_counts(results, request.user), has_next=has_next,
                           prev_page=page - 1 if page > 2 else None, next_page=page + 1)
    return render(request, "pages/explore.html", context, status=status)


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
    ("signal", "Uptime, \"up\" states"),
    ("band-bg", "Dark statement strips"),
    ("danger", "Errors, destructive actions"),
]


def styleguide(request):
    """Усі компоненти в обох темах (лише з DEBUG).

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


def content_page(request, slug):
    """Markdown-сторінка за slug або 404."""
    page = load_page(slug)
    if page is None:
        raise Http404
    return render(request, "pages/content_page.html", {"page": page})


LEGAL_PAGES = ("privacy", "terms", "cookies")


def legal_page(request, slug):
    """Юридичні сторінки: privacy, terms, cookies.

    /legal/privacy/, /legal/terms/, /legal/cookies/. Only these: other content pages have their own URLs."""
    if slug not in LEGAL_PAGES:
        raise Http404
    return content_page(request, slug)
