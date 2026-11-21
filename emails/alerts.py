"""Сповіщення про стан проєкту: домен не підтверджено, Steady отримано/втрачено, сайт лежить/знову працює.

Hooked where the events are already recorded, without repeating any proof rule:
- hallmark changes come from projects/hallmark_history.record_hallmarks (the one place that sees a mark appear or
  go, computed by compute_hallmarks), called with notify=True only for changes caused by checks (a domain
  re-check, an uptime check), never for the owner's own edits;
- uptime comes from `check_uptime` after each check is saved.
Each function returns quickly when EMAIL_NOTIFICATIONS_ENABLED is off and never raises into the caller.
"""
import logging
from datetime import timedelta
from urllib.parse import urlsplit

from django.utils import timezone

from config.site import absolute_url
from projects.models import Project
from verification.uptime import STEADY_MIN_PERCENT, WINDOW_DAYS

from . import prefs as mail_prefs
from .models import EmailOutbox, UptimeAlertState
from .outbox import enqueue

logger = logging.getLogger(__name__)

Kind = EmailOutbox.Kind
# A site counts as down after this many failed checks in a row (checks run about every 3 hours, so 2 in a row is
# a site that has not answered for at least 3 hours, not a single network hiccup).
DOWN_AFTER_FAILURES = 2
# At most one "down" email per project in this window, however often the site flaps.
DOWN_EMAIL_EVERY = timedelta(hours=24)


# Контекст листа про проєкт: назва, адреса сторінки, домен.
def _project_context(project):
    return {"project": project, "project_name": project.name,
            "project_url": absolute_url(project.get_absolute_url()),
            "domain": urlsplit(project.live_url or "").hostname or project.live_url, "steady_percent": STEADY_MIN_PERCENT, "window_days": WINDOW_DAYS}


# Чи варто писати про цей проєкт: він не знятий модераторами.
def _alertable(project):
    return project is not None and project.status != Project.Status.REMOVED


# Реагує на зміни штампів після перевірки: Domain verified втрачено, Steady отримано чи втрачено.
def hallmarks_changed(project_id, changes):
    """`changes`: {kind: "earned" | "lost"} from record_hallmarks. Queues at most one email per change set."""
    if not mail_prefs.enabled() or not changes:
        return
    try:
        project = Project.objects.select_related("owner").filter(pk=project_id).first()
        if not _alertable(project):
            return
        context = _project_context(project)
        if changes.get("live") == "lost":
            # Steady depends on Domain verified: one email says both.
            enqueue(project.owner, Kind.DOMAIN_LOST, {**context, "steady_lost": changes.get("steady") == "lost"},
                    project=project)
        elif changes.get("steady") == "lost":
            enqueue(project.owner, Kind.STEADY_LOST, context, project=project)
        elif changes.get("steady") == "earned":
            enqueue(project.owner, Kind.STEADY_EARNED, context, project=project)
    except Exception as error:  # noqa: BLE001 - an email problem must never break a check
        logger.error("hallmark alert for project %s failed: %s", project_id, type(error).__name__)


# Після кожної перевірки аптайму: лист «не відповідає» після кількох невдач поспіль і «знову працює».
def uptime_checked(project, check):
    """Queue "site down" after DOWN_AFTER_FAILURES failures in a row (at most once in 24 hours per project) and
    "back up" on the first success after an outage that was announced."""
    if not mail_prefs.enabled() or check is None:
        return
    try:
        _uptime_checked(project, check)
    except Exception as error:  # noqa: BLE001
        logger.error("uptime alert for project %s failed: %s", project.pk, type(error).__name__)


# Логіка стану недоступності (окремо, щоб помилка не зламала перевірку).
def _uptime_checked(project, check):
    state = UptimeAlertState.objects.filter(project=project).first()
    if check.ok:
        if state and state.down_since:
            if state.notified and _alertable(project):
                enqueue(project.owner, Kind.SITE_UP,
                        {**_project_context(project), "down_since": state.down_since}, project=project)
            state.down_since, state.notified = None, False
            state.save(update_fields=["down_since", "notified"])
        return
    state = state or UptimeAlertState(project=project)
    if state.down_since is None:
        state.down_since = check.checked_at
    recent = list(project.uptime_checks.order_by("-checked_at", "-pk").values_list("ok", flat=True)[:DOWN_AFTER_FAILURES])
    now = timezone.now()
    due = (len(recent) == DOWN_AFTER_FAILURES and not any(recent) and not state.notified
           and (state.last_down_email_at is None or now - state.last_down_email_at >= DOWN_EMAIL_EVERY))
    if due and _alertable(project):
        queued = enqueue(project.owner, Kind.SITE_DOWN,
                         {**_project_context(project), "down_since": state.down_since,
                          "status_code": check.status_code, "failures": DOWN_AFTER_FAILURES}, project=project)
        if queued:
            state.notified, state.last_down_email_at = True, now
    state.save()
