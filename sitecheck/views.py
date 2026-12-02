"""Site check pages: the owner's "Run site check" button and the full report."""
import math

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST, require_safe

from projects.views import owner_project

from . import present, service
from .flags import feature_required
from .models import SiteCheck


# The owner's "Run site check" button: POST only, and it takes no input. The host is never read from the request.
@feature_required
@owner_project
@require_POST
def run(request, project):
    back = project.get_absolute_url() + "#site-check"
    try:
        check = service.run_manual(request.user, project)
    except service.SiteCheckDenied as exc:
        messages.error(request, present.locked_text(exc.code))
    except service.SiteCheckLimited as exc:
        if exc.kind == "project":
            minutes = max(1, math.ceil(exc.seconds / 60))
            messages.error(request, ngettext(
                "This project was checked a moment ago. You can run the next check in %(minutes)d minute.",
                "This project was checked a moment ago. You can run the next check in %(minutes)d minutes.",
                minutes) % {"minutes": minutes})
        else:
            messages.error(request, _("You have used all %(limit)d site checks for today. Try again later.")
                           % {"limit": service.USER_DAILY_LIMIT})
    else:
        if check.status == SiteCheck.Status.UNREACHABLE:
            messages.error(request, present.unreachable_text(check.error))
        else:
            messages.success(request, _("Site check finished."))
    return redirect(back)


# The full report of the latest check. Owner only (anyone else gets a 404 from owner_project); never indexed.
@feature_required
@owner_project
@require_safe
def report(request, project):
    check = service.latest_done(project)
    panel = service.panel(request.user, project)
    response = render(request, "sitecheck/report.html", {
        "project": project,
        "check": check,
        "items": present.describe_all(check) if check is not None else [],
        "count_lines": present.count_lines(check.counts) if check is not None else [],
        "unreachable_text": present.unreachable_text(check.error) if check is not None and check.error else "",
        "history": SiteCheck.objects.filter(project=project).exclude(status=SiteCheck.Status.RUNNING)[:10],
        "site_check": panel,
        "locked_text": present.locked_text(panel["state"]) if not panel["access"].ok else "",
    })
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Cache-Control"] = "private, no-store"
    return response
