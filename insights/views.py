"""Маячок перегляду (POST) і сторінка статистики власника /settings/insights/."""
import hashlib
import hmac

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.features import INSIGHTS_HISTORY, INSIGHTS_PROJECTS, can_use
from accounts.forms import SETTINGS_SECTIONS
from accounts.models import User
from config.ratelimit import is_limited
from config.site import absolute_url
from moderation.visibility import visible_users
from projects.models import Project
from social.queries import published_projects
from support.antispam import client_ip

from . import stats
from .models import InsightCounter
from .track import track

# Beacons per visitor per hour; more is a script, not a person. Counted under a salted hash, never the address.
BEACON_LIMIT = 300


# Порожня відповідь 204: маячок нічого не повідомляє про те, чи було враховано.
def _no_content():
    response = HttpResponse(status=204)
    response["Cache-Control"] = "no-store"
    return response


# Приймає маячок перегляду профілю ("u") або проєкту ("p"); рахує лише публічні об'єкти.
@require_POST
def beacon(request, target, pk):
    """POST /i/view/<u|p>/<id>/ from insights.js once the page was really seen (CSRF-protected like any POST).

    Always 204, so it says nothing about the object. Hidden, draft or unknown objects are simply not counted."""
    ip_hash = hmac.new(settings.SECRET_KEY.encode(), f"insights-ip:{client_ip(request)}".encode(),
                       hashlib.sha256).hexdigest()[:32]
    if is_limited("insights-beacon", ip_hash, BEACON_LIMIT, 3600):
        return _no_content()
    if target == "u":
        owner_id = (visible_users(User.objects.filter(pk=pk, is_system_account=False))
                    .values_list("pk", flat=True).first())
        if owner_id:
            track(request, InsightCounter.Kind.PROFILE_VIEW, owner_id)
    elif target == "p":
        owner_id = published_projects().filter(pk=pk).values_list("owner_id", flat=True).first()
        if owner_id:
            track(request, InsightCounter.Kind.PROJECT_VIEW, owner_id, pk)
    else:
        raise Http404
    return _no_content()


# Сторінка статистики лише для власника: тиждень, 12 тижнів, проєкти; ?project=<slug> — один проєкт.
@login_required
@require_GET
def insights_page(request):
    """Private statistics of the signed-in person. Another person's project in ?project= is a 404."""
    user = request.user
    now = timezone.now()
    project = None
    slug = request.GET.get("project")
    by_project = can_use(user, INSIGHTS_PROJECTS)
    if slug:
        project = get_object_or_404(Project.objects.exclude(status=Project.Status.REMOVED), owner=user, slug=slug)
        if not by_project:
            return redirect("insights:page")
    can_history = can_use(user, INSIGHTS_HISTORY)
    can_projects = by_project and project is None
    rows = stats.history(user, now, project) if can_history else []
    context = {
        "sections": SETTINGS_SECTIONS, "section": "insights",
        "project": project,
        "summary": stats.week_summary(user, now, project),
        "week_number": now.isocalendar().week,
        "empty": not stats.has_any(user),
        "can_history": can_history,
        "history": rows,
        "chart": stats.chart(rows) if rows else None,
        "projects": stats.per_project(user, now) if can_projects else [],
        "profile_url": absolute_url(reverse("accounts:profile", args=[user.username])),
    }
    response = render(request, "insights/insights.html", context)
    response["Cache-Control"] = "private, no-store"
    return response
