"""Дані для публічної сторінки профілю.

Data for the public profile page."""
from django.db.models import Count
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from .contact import public_contact

from projects.models import BuildLogEntry, Project, Tool
from social.queries import follower_count, project_rows
from verification.uptime import with_uptime


# Опубліковані проєкти людини, нові спершу.
def profile_projects(person, *, history=False, card_user=None):
    """Опубліковані проєкти людини, нові спершу.

    Published projects of `person`, newest first. Others' drafts and hidden ones never appear."""
    public = Project.objects.filter(owner=person, status=Project.Status.PUBLISHED).order_by("-launched_at", "-created_at")
    if card_user is not None:
        return list(project_rows(public, card_user))
    rows = with_uptime(
        public
        .prefetch_related("screenshots", "domain_verifications")
        .select_related("owner", "repo_link")
    )
    return list(rows.prefetch_related("hallmark_records") if history else rows)


# Чернетки й приховані проєкти (лише для власника).
def profile_drafts(person, user):
    """Чернетки й приховані проєкти (лише для власника).

    Unpublished and hidden projects. Shown to the owner only (the view checks that)."""
    drafts = Project.objects.filter(owner=person).exclude(status=Project.Status.PUBLISHED)
    return list(project_rows(drafts, user).order_by("-updated_at", "-pk"))


# Лічильники під іменем: проєкти, марки, підписники.
def profile_stats(person, projects=None):
    """Лічильники під іменем: проєкти, марки, підписники.

    Counts shown under the name. Hallmarks are counted over published projects only.

    Pass the list from `profile_projects` to avoid a second query. 
    """
    if projects is None:
        projects = profile_projects(person)
    hallmarks = sum(p.hallmarks.earned_count for p in projects)
    return {"projects": len(projects), "hallmarks": hallmarks, "followers": follower_count(person),
            "verified": sum(bool(p.hallmarks.earned_count) for p in projects)}


TABS = ("projects", "proof", "log", "about")
LOG_SHOWN = 30
BUILT_WITH_SHOWN = 6


# Закріплені проєкти, які досі публічні, у порядку закріплення (не більше ліміту: 3, з Pro — 10).
def profile_pinned(person, projects, limit=None):
    """Закріплені проєкти, які досі публічні, у порядку закріплення.

    The pinned projects that are still public, in pin order. `projects` is the list from profile_projects,
    so a project that was unpublished, removed or hidden since is simply not there (no extra query).
    `limit` (accounts.features.pinned_limit): pins beyond it are kept in the database, only not shown (after Pro ends
    they come back with Pro)."""
    public = {p.pk: p for p in projects}
    shown = [public[pin.project_id] for pin in person.pins.all() if pin.project_id in public]
    return shown[:limit] if limit is not None else shown


# Останні записи журналу збірки з усіх проєктів людини.
def profile_log(person):
    """Останні записи журналу збірки з усіх проєктів людини.

    Newest build-log updates across the person's published projects, with the project (one query)."""
    return list(
        BuildLogEntry.objects.filter(project__owner=person, project__status=Project.Status.PUBLISHED)
        .select_related("project__owner").order_by("-created_at", "-pk")[:LOG_SHOWN]
    )


# AI-інструменти, які людина вказує найчастіше.
def profile_built_with(person):
    """AI-інструменти, які людина вказує найчастіше.

    The AI tools used most often across published projects. Self-declared, so the page says so."""
    return list(
        Tool.objects.filter(projects__owner=person, projects__status=Project.Status.PUBLISHED)
        .annotate(n=Count("projects")).order_by("-n", "name")[:BUILT_WITH_SHOWN]
    )


# Поєднує чинні штампи з датами історії для профілю та проєкту.
def dated_marks(project, include_unearned=False):
    from verification.domain import current_row

    records = {row.kind: row for row in project.hallmark_records.all()}
    marks = []
    for mark in project.hallmarks:
        if not (mark.earned or include_unearned):
            continue
        row = records.get(mark.kind)
        first, confirmed = None, None
        if mark.earned:
            evidence = (getattr(project, "repo_link", None) if mark.kind == "authored"
                        else current_row(project) if mark.kind == "live" else None)
            checked = getattr(evidence, "checked_at", None) or getattr(evidence, "last_confirmed_at", None)
            first = row.first_earned_at if row else mark.earned_at
            confirmed = row.last_confirmed_at if row else checked
        marks.append({"kind": mark.kind, "earned": mark.earned, "first": first, "confirmed": confirmed, "mark": mark})
    return marks


# Групує чинні штампи за проєктами для стіни доказів.
def proof_wall(projects):
    groups = []
    for project in projects:
        marks = dated_marks(project)
        if marks:
            groups.append((project, marks))
    return groups


# Повертає вісім кроків заповнення та посилання на потрібні дії.
def completion_steps(person, projects):
    settings_url = reverse("accounts:settings")
    new = reverse("projects:new")
    candidate = next((p for p in projects if p.safe_live_url), projects[0] if projects else None)
    domain = new
    if candidate:
        anchor = "#domain-title" if candidate.safe_live_url else "#id_live_url"
        domain = reverse("projects:edit", args=[person.username, candidate.slug]) + anchor
    return [
        (_("Profile picture"), bool(person.avatar), settings_url + "#id_avatar_file"),
        (_("Headline"), bool(person.headline), settings_url + "#id_headline"),
        (_("Status"), bool(person.status), settings_url + "?section=hiring#id_status"),
        (_("Specialization"), bool(person.specialization), settings_url + "?section=hiring#id_specialization"),
        (_("Skills and tools"), person.skills.exists(), settings_url + "?section=skills#id_skills_text"),
        (_("Contact address"), bool(public_contact(person)), settings_url + "?section=hiring#id_contact_url"),
        (_("Publish your first project"), bool(projects), new),
        (_("Verify your first domain"), any(p.hallmarks["live"].earned for p in projects), domain),
    ]
