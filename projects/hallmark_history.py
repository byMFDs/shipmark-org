"""Фіксує дати життя штампів за результатом спільних правил."""
from collections import deque

from django.db import connections, transaction
from django.db.models import Q
from django.utils import timezone

from moderation.models import AuditLog
from verification.domain import LIVE_MAX_AGE, current_row
from verification.models import DomainVerification, UptimeCheck
from verification.uptime import WINDOW, steady_rule

from .models import Project
from .proof import compute_hallmarks

AUDIT_STATES = {"earned": True, "approved": True, "removed": False,
                "needs_review": False, "needs_recheck": False}


# Оновлює історію лише для штампів, яких стосується зміна; з notify=True повідомляє про зміни (emails/alerts.py).
def record_hallmarks(project_id, kinds, *, using="default", backfill=False, notify=False):
    """Record first-earned / confirmed / lost dates. With `notify`, every mark that appeared or went is passed to
    emails.alerts.hallmarks_changed after the commit (only checks pass notify, never the owner's own edits)."""
    changes = {}
    with transaction.atomic(using=using):
        lock = {"no_key": True} if connections[using].features.has_select_for_no_key_update else {}
        project = Project.objects.using(using).select_for_update(**lock).filter(pk=project_id).first()
        if project is None:
            return
        now = timezone.now()
        marks = compute_hallmarks(project, now)
        records = {row.kind: row for row in project.hallmark_records.all()}
        audit = audited_dates(project) if backfill else {}
        repo = getattr(project, "repo_link", None)
        domain = current_row(project)
        last_check = None
        if "steady" in kinds and marks["steady"].earned:
            latest = UptimeCheck.objects.using(using).filter(project=project).order_by("-checked_at").first()
            last_check = latest.checked_at if latest else None
        dates = {
            "authored": max((dt for dt in (getattr(repo, "checked_at", None),
                                          getattr(repo, "reviewed_at", None)) if dt), default=now),
            "live": getattr(domain, "last_confirmed_at", None) or now,
            "steady": max((dt for dt in (last_check, getattr(domain, "last_confirmed_at", None)) if dt), default=now),
        }
        if backfill and marks["steady"].earned and domain and domain.verified_at:
            first_steady = first_sample_with_steady(project, domain.verified_at, now)
            if first_steady:
                audit["steady"] = (first_steady, None, None)
        if backfill and domain and domain.verified_at and domain.last_confirmed_at and not marks["live"].earned:
            first, confirmed, lost = audit.get("live", (None, None, None))
            expiration = min(now, domain.last_confirmed_at + LIVE_MAX_AGE)
            failed_at = domain.last_checked_at if domain.status == DomainVerification.Status.FAILED else None
            audit["live"] = (
                min(first or domain.verified_at, domain.verified_at),
                max(confirmed or domain.last_confirmed_at, domain.last_confirmed_at),
                max(lost or failed_at or expiration, domain.last_confirmed_at),
            )
        for kind in kinds:
            mark = marks[kind]
            row = records.get(kind)
            first, last_earned, last_loss = audit.get(kind, (None, None, None))
            confirmed = max(dates[kind], mark.earned_at or dates[kind], last_earned or dates[kind])
            if mark.earned:
                earned_at = min(dt for dt in (first, mark.earned_at, confirmed) if dt)
                if row is None or row.lost_at is not None:
                    changes[kind] = "earned"
                if row is None:
                    project.hallmark_records.create(kind=kind, first_earned_at=earned_at,
                                                    last_confirmed_at=confirmed)
                elif row.lost_at is not None or row.last_confirmed_at < confirmed or row.first_earned_at > earned_at:
                    row.first_earned_at = min(row.first_earned_at, earned_at)
                    row.last_confirmed_at = max(row.last_confirmed_at, confirmed)
                    row.lost_at = None
                    row.save(update_fields=["first_earned_at", "last_confirmed_at", "lost_at"])
            elif row and row.lost_at is None:
                changes[kind] = "lost"
                row.lost_at = last_loss if last_loss and last_loss >= row.last_confirmed_at else now
                row.save(update_fields=["lost_at"])
            elif row is None and first and last_earned and last_loss and last_earned <= last_loss:
                project.hallmark_records.create(kind=kind, first_earned_at=first,
                                                last_confirmed_at=last_earned, lost_at=last_loss)
    if notify and changes and not backfill:
        from emails.alerts import hallmarks_changed

        transaction.on_commit(lambda: hallmarks_changed(project_id, changes), using=using)


# Знаходить перший збережений зразок із достатнім аптаймом.
def first_sample_with_steady(project, verified_at, now):
    samples = (project.uptime_checks.filter(checked_at__lte=now)
               .order_by("checked_at", "pk").values_list("checked_at", "ok"))
    window = deque()
    successes = 0
    for checked_at, ok in samples.iterator():
        while window and window[0][0] < checked_at - WINDOW:
            successes -= window.popleft()[1]
        window.append((checked_at, ok))
        successes += ok
        if checked_at >= verified_at and steady_rule(successes, len(window)):
            return checked_at
    return None


# Витягає перше отримання й останню відому зміну з журналу перевірок.
def audited_dates(project):
    dates = {}
    events = (AuditLog.objects.using(project._state.db)
              .filter(target_type="projects.project", target_id=str(project.pk))
              .filter(Q(action__startswith="hallmark.") | Q(action="moderation.repo.approved"))
              .order_by("created_at", "pk").values_list("action", "created_at"))
    for action, at in events:
        parts = action.split(".", 2)
        if len(parts) != 3:
            continue
        _, kind, state = parts
        if action == "moderation.repo.approved":
            kind = "authored"
        earned = AUDIT_STATES.get(state)
        first, last_earned, last_loss = dates.get(kind, (None, None, None))
        if earned is True:
            dates[kind] = (first or at, at, last_loss)
        elif earned is False and first:
            dates[kind] = (first, last_earned, at)
    return dates
