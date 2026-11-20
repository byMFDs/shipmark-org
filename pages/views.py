"""Загальні сторінки: лендинг, Discover, styleguide, контент і юридичні сторінки."""
from datetime import timedelta

from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts import people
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
HERO_CANDIDATES = 8  # projects with the most marks by the SQL estimate, re-checked with compute_hallmarks


EXAMPLE_CHECKS_PER_DAY = 96  # one check every 15 minutes
EXAMPLE_INCIDENT_DAY = 12


# Вигадані дані аптайму для прикладу на лендингу.
def example_uptime():
    """Вигадані дані аптайму для прикладу на лендингу.

    Example data for the illustrative project on the landing page only (it is labelled "Example data" there).
    Never used for a real project: real pages read UptimeCheck rows through uptime_summary().
    29 days with every check up and one day with a single failed check: 2,879 of 2,880, shown as 99.9% by the
    real rule (percent() rounds down to one decimal)."""
    days = [Day(None, total=EXAMPLE_CHECKS_PER_DAY, ok=EXAMPLE_CHECKS_PER_DAY) for _ in range(30)]
    days[EXAMPLE_INCIDENT_DAY] = Day(None, total=EXAMPLE_CHECKS_PER_DAY, ok=EXAMPLE_CHECKS_PER_DAY - 1)
    return Summary(ok=sum(d.ok for d in days), total=sum(d.total for d in days), last_checked_at=None, days=days)


# Стовпчики прикладу на лендингу: стан із даних, висота — візуальний ритм.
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


# Справжній опублікований проєкт з найбільшою кількістю зароблених марок або None.
def hero_project(user, now=None):
    """Справжній опублікований проєкт з найбільшою кількістю зароблених марок або None.

    The real published project with the most earned hallmarks, for the hero card. The SQL estimate
    (social.ranking.with_marks) picks a few candidates in one query; compute_hallmarks, the one definition, decides.
    Ties go to the newest launch. None when no public project has earned a mark yet: the page then shows the
    example card, labelled "Example", never a real project dressed up."""
    now = now or timezone.now()
    rows = with_marks(project_rows(published_projects(), user), now).filter(marks__gte=1)
    candidates = list(rows.order_by("-marks", "-event_at", "-pk")[:HERO_CANDIDATES])
    best = max(candidates, key=lambda project: project.hallmarks.earned_count, default=None)
    if best is None or not best.hallmarks.earned_count:
        return None
    return best


# Перевірені факти для картки в герої: репозиторій, домен, аптайм (лише те, що підтверджено).
def hero_facts(project):
    """Перевірені факти для картки в герої: репозиторій, домен, аптайм (лише те, що підтверджено).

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


# Приклад рядка Markdown для README, коли справжнього проєкту з марками ще немає (підписано «Example»).
def example_badge():
    """Приклад рядка Markdown для README, коли справжнього проєкту з марками ще немає (підписано «Example»)."""
    return {"markdown": f"[![{branding.SITE_NAME}: your project]({absolute_url('/badge/you/your-project.svg')})]"
                        f"({absolute_url('/u/you/your-project/')})"}


# Числа правил перевірок з коду (критерії марок і FAQ на головній), щоб текст ніколи не розходився з proof.py.
def proof_numbers():
    """Числа правил перевірок з коду (критерії марок і FAQ на головній), щоб текст ніколи не розходився з proof.py."""
    return {
        "steady_percent": uptime.STEADY_MIN_PERCENT,
        "steady_checks": uptime.STEADY_MIN_CHECKS,
        "window_days": uptime.WINDOW_DAYS,
        "reverify_days": domains.REVERIFY_AFTER.days,
        "live_days": domains.LIVE_MAX_AGE.days,
    }


# Головна для гостей; людина з акаунтом одразу йде в For You.
def landing(request):
    """Головна для гостей; людина з акаунтом одразу йде в For You.

    Signed-out visitors only: people with an account go straight to their feed (/feed/, "For You").
    Order: hero (with the real project with the most marks, or the example card), how it works, what is checked and
    what is self-declared, who it is for, recently shipped (only with 3+ real projects), the README badge, FAQ,
    closing. Part 5 turns "Recently shipped" into "Shipped this week" (pages/_recently_shipped.html)."""
    if request.user.is_authenticated:
        return redirect("social:feed")
    hero = hero_project(request.user)
    recent = list(project_rows(published_projects(), request.user).order_by("-event_at", "-pk")[:RECENT_ON_LANDING])
    summary = example_uptime()
    return render(request, "pages/landing.html", {
        "hero": hero,
        "hero_facts": hero_facts(hero) if hero else None,
        "badge": embed_snippets(hero.owner, hero) if hero else example_badge(),
        # Whole rows of three on wide screens (3 or 6 cards, never a lonely row); none below RECENT_MIN.
        "recent": recent[: len(recent) // 3 * 3] if len(recent) >= RECENT_MIN else [],
        "numbers": proof_numbers(),
        "github_configured": settings.GITHUB_OAUTH_CONFIGURED,
        "builders_url": reverse("pages:builders"),
        "example_uptime": summary, "example_bars": example_bars(summary),
    })


# Discover з вкладками Projects і People.
def explore_view(request):
    """Відкриває проєкти або каталог Builders на сумісному URL."""
    if request.GET.get("tab") in ("people", "builders"):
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


# Discover → People: пошук за іменем користувача.
def people_view(request):
    """Показує спільний каталог з пошуком, фільтрами й пагінацією."""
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
    ("signal", "Uptime, \"up\" states"),
    ("band-bg", "Dark statement strips"),
    ("danger", "Errors, destructive actions"),
]


# Усі компоненти в обох темах (лише з DEBUG).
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


# Markdown-сторінка за slug або 404.
def content_page(request, slug):
    """Markdown-сторінка за slug або 404."""
    page = load_page(slug)
    if page is None:
        raise Http404
    return render(request, "pages/content_page.html", {"page": page})


# How proof works: зміст угорі й повний штамп біля розділу кожної марки.
def how_proof_works(request):
    """How proof works: зміст угорі й повний штамп біля розділу кожної марки.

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


# Юридичні сторінки: privacy, terms, cookies.
def legal_page(request, slug):
    """Юридичні сторінки: privacy, terms, cookies.

    /legal/privacy/, /legal/terms/, /legal/cookies/. Only these: other content pages have their own URLs."""
    if slug not in LEGAL_PAGES:
        raise Http404
    return content_page(request, slug)
