"""Public SVG badges without sign-in, session or cookies.

Public SVG badges. No login, no session, no cookies.

Unknown, draft, hidden and suspended all give the same neutral badge with status 200, so a README
never shows a broken image and the badge does not reveal which of those cases it was.
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpResponse
from django.utils import timezone, translation
from django.utils.cache import patch_cache_control
from django.views.decorators.http import require_safe

from accounts.features import BADGE_STYLES, can_use
from accounts.profile import profile_projects
from accounts.shipweek import shipped_weeks, streak
from moderation.visibility import visible_owner, visible_users
from verification.uptime import with_uptime

from . import badges
from .models import Project

FOUND_MAX_AGE = 3600
NOT_FOUND_MAX_AGE = 300  # short, so a badge pasted before publishing starts working soon


# An SVG response with caching and a strict CSP.
def _svg(svg, max_age):
    """An SVG response with caching and a strict CSP."""
    response = HttpResponse(svg, content_type="image/svg+xml; charset=utf-8")
    patch_cache_control(response, public=True, max_age=max_age)
    # If the file is opened on its own, it may not run anything or load anything.
    response["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    return response


# Return the public SVG of a published project.
@require_safe
def project_badge(request, username, slug):
    """Project badge; an unknown or hidden one gives a neutral badge."""
    project = (
        with_uptime(visible_owner(Project.objects).select_related("owner", "repo_link").prefetch_related("domain_verifications"))
        .filter(owner__username__iexact=username, slug=slug, status=Project.Status.PUBLISHED)
        .first()
    )
    if project is None:
        return _svg(badges.not_found_badge(), NOT_FOUND_MAX_AGE)
    earned = {mark.kind for mark in project.hallmarks if mark.earned}
    return _svg(badges.project_badge(project.name, earned), FOUND_MAX_AGE)


# Return the classic or localised builder badge.
@require_safe
def profile_badge(request, username):
    """Profile badge with the number of marks."""
    person = visible_users(get_user_model().objects.filter(is_system_account=False)).filter(username__iexact=username).first()
    if person is None:
        return _svg(badges.not_found_badge(), NOT_FOUND_MAX_AGE)
    counts = [project.hallmarks.earned_count for project in profile_projects(person)]
    style = request.GET.get("style")
    if style in badges.PRO_STYLES:
        # Pro styles only while the owner has Pro; otherwise the classic badge (a README never breaks).
        if not can_use(person, BADGE_STYLES):
            return _svg(badges.profile_badge(person.username, sum(counts)), NOT_FOUND_MAX_AGE)
        weeks = streak(shipped_weeks(person.pk), timezone.now())
        svg = badges.styled_profile_badge(person.username, style, verified=sum(bool(c) for c in counts), weeks=weeks)
        return _svg(svg, FOUND_MAX_AGE)
    if style != "builder":
        return _svg(badges.profile_badge(person.username, sum(counts)), FOUND_MAX_AGE)

    language = request.GET.get("lang", "en")
    if language not in dict(settings.LANGUAGES):
        language = "en"
    weeks = shipped_weeks(person.pk)
    builder = (sum(bool(count) for count in counts), streak(weeks, timezone.now()))
    with translation.override(language):
        svg = badges.profile_badge(person.username, sum(counts), builder=builder)
    response = _svg(svg, FOUND_MAX_AGE)
    response["Content-Language"] = language
    return response
