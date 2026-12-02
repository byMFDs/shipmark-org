"""Site check service: who may check what, how often, and how a result is stored.

This module is the single place that decides. Views call it, the daily command calls it, and both are refused here
(not only in a template) when the project is not the signed-in owner's, not published, or has no verified domain.
The host that is scanned is never an argument: it is always read from the project's own saved live URL, and it must
belong to a domain row that passed verification (verification/domain.py).
"""
import logging
import math
from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from projects.models import Project
from verification import domain as domains

from . import present
from .models import SiteCheck
from .scanner.findings import findings_hash
from .scanner.run import Unreachable, scan

logger = logging.getLogger(__name__)

MANUAL_COOLDOWN = timedelta(minutes=10)  # one manual check per project
USER_DAILY_LIMIT = 10  # manual checks per user ...
USER_WINDOW = timedelta(hours=24)  # ... in this window
SCHEDULE_INTERVAL = timedelta(hours=24)  # scheduled checks: at most one per project in this time
KEEP_CHECKS = 30  # stored checks per project; older ones are pruned

# What a gate can answer.
OK = "ok"
ANONYMOUS = "anonymous"
NOT_OWNER = "not_owner"
SUSPENDED = "suspended"
UNPUBLISHED = "unpublished"
NO_DOMAIN = "no_domain"  # the project has no usable live address yet
UNVERIFIED = "unverified"  # the domain is not verified (or its proof is out of date)

# What a scheduled run can answer.
SKIPPED = "skipped"
UNCHANGED = "unchanged"
STORED = "stored"


class SiteCheckDenied(Exception):
    """The gate said no. `code` is one of the gate states above (never OK)."""

    # Keep the gate state.
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class SiteCheckLimited(Exception):
    """A rate limit says wait. `kind` is "project" or "user"; `seconds` is how long."""

    # Keep which limit and how long.
    def __init__(self, kind, seconds):
        super().__init__(f"{kind}: {seconds}")
        self.kind = kind
        self.seconds = seconds


@dataclass(frozen=True)
class Access:
    """The answer of a gate: a state and, when it is OK, the exact host that may be checked."""

    state: str
    host: str = ""

    # Whether a check may run.
    @property
    def ok(self):
        return self.state == OK


# The gate for a project, whoever asks: the owner must be in good standing, the project published, and its live
# address must be on a domain that is verified now. The host returned is taken from the saved live URL.
def project_access(project):
    owner = project.owner
    if owner.is_suspended or not owner.is_active:
        return Access(SUSPENDED)
    if project.status != Project.Status.PUBLISHED:
        return Access(UNPUBLISHED)
    host = domains.host_from_url(project.live_url)
    if host is None:
        return Access(NO_DOMAIN)
    row = domains.current_row(project)
    if row is None or row.domain_key != domains.domain_key(host) or not domains.row_is_live(row):
        return Access(UNVERIFIED)
    return Access(OK, host=host)


# The gate for a person: they must be signed in and own the project, then the project gate applies.
def access_for(user, project):
    if user is None or not getattr(user, "is_authenticated", False):
        return Access(ANONYMOUS)
    if project.owner_id != user.pk:
        return Access(NOT_OWNER)
    return project_access(project)


# The newest stored check that has finished (or None).
def latest_done(project):
    return SiteCheck.objects.filter(project=project).exclude(status=SiteCheck.Status.RUNNING).first()


# Whole seconds from now until a moment, at least 1.
def _seconds_until(moment, now):
    return max(1, math.ceil((moment - now).total_seconds()))


# The rate limit that applies to the next manual check, as (kind, seconds), or None when one may run now.
def manual_wait(user, project, now=None):
    now = now or timezone.now()
    last = (SiteCheck.objects.filter(project=project, trigger=SiteCheck.Trigger.MANUAL)
            .order_by("-created_at").values_list("created_at", flat=True).first())
    if last is not None and now - last < MANUAL_COOLDOWN:
        return "project", _seconds_until(last + MANUAL_COOLDOWN, now)
    recent = list(SiteCheck.objects.filter(triggered_by=user, trigger=SiteCheck.Trigger.MANUAL,
                                           created_at__gt=now - USER_WINDOW)
                  .order_by("created_at").values_list("created_at", flat=True))
    if len(recent) >= USER_DAILY_LIMIT:
        return "user", _seconds_until(recent[len(recent) - USER_DAILY_LIMIT] + USER_WINDOW, now)
    return None


def run_manual(user, project, *, fetch=None, now=None):
    """The owner's "Run site check": gate, rate limits, then one scan of the project's verified domain.

    Raises SiteCheckDenied or SiteCheckLimited. The row is created (as running) before the site is contacted, in a
    transaction that locks the project row, so two simultaneous clicks cannot both pass the limits.
    """
    now = now or timezone.now()
    access = access_for(user, project)
    if not access.ok:
        raise SiteCheckDenied(access.state)
    with transaction.atomic():
        Project.objects.select_for_update().get(pk=project.pk)  # one at a time per project (PostgreSQL)
        wait = manual_wait(user, project, now)
        if wait is not None:
            raise SiteCheckLimited(*wait)
        check = SiteCheck.objects.create(
            project=project, triggered_by=user, trigger=SiteCheck.Trigger.MANUAL, status=SiteCheck.Status.RUNNING,
            domain=access.host, created_at=now, checked_at=now,
        )
    _finish(check, fetch=fetch, now=now)
    _prune(project)
    return check


def run_scheduled(project, *, fetch=None, now=None):
    """The daily re-check of one project: returns SKIPPED, UNCHANGED or STORED.

    Skipped when the gate says no, when the owner never ran a check (nothing is scanned unasked), or when the project
    was checked in the last 24 hours. The run is claimed with a compare-and-swap on `checked_at`, so two overlapping
    commands cannot check the same project twice. A result is stored only when the findings changed.
    """
    now = now or timezone.now()
    access = project_access(project)
    if not access.ok:
        return SKIPPED
    newest = SiteCheck.objects.filter(project=project).first()
    previous = latest_done(project)
    if newest is None or previous is None or now - newest.checked_at < SCHEDULE_INTERVAL:
        return SKIPPED
    claimed = SiteCheck.objects.filter(pk=newest.pk, checked_at=newest.checked_at).update(checked_at=now)
    if not claimed:
        return SKIPPED
    probe = SiteCheck(project=project, trigger=SiteCheck.Trigger.SCHEDULED, domain=access.host, created_at=now,
                      checked_at=now)
    _finish(probe, fetch=fetch, now=now, save=False)
    if probe.findings_hash == previous.findings_hash:
        SiteCheck.objects.filter(pk=previous.pk).update(checked_at=now)
        return UNCHANGED
    probe.save()
    _prune(project)
    return STORED


# The projects the daily command looks at: published, with at least one finished check (the owner asked for it).
def scheduled_candidates():
    ids = (SiteCheck.objects.exclude(status=SiteCheck.Status.RUNNING)
           .values_list("project_id", flat=True).distinct())
    return (Project.objects.filter(pk__in=ids, status=Project.Status.PUBLISHED)
            .select_related("owner").prefetch_related("domain_verifications"))


# Run the scan for `check` and write the outcome onto it (saved unless `save` is False).
def _finish(check, *, fetch, now, save=True):
    try:
        result = scan(check.domain, fetch=fetch)
    except Unreachable as exc:
        _apply_unreachable(check, exc.code, now)
    except Exception:  # noqa: BLE001  a bug in a check must not leave a row "running" forever
        logger.exception("Site check crashed for %s", check.domain)
        _apply_unreachable(check, "internal", now)
    else:
        check.status = SiteCheck.Status.DONE
        check.findings = result.findings
        check.counts = result.counts
        check.stack = result.stack[:120]
        check.files_checked = result.files_checked
        check.duration_ms = result.duration_ms
        check.notes = result.notes
        check.findings_hash = findings_hash(result.findings)
        check.checked_at = now
    if save:
        check.save()


# Record that the site could not be reached (nothing was analysed).
def _apply_unreachable(check, code, now):
    check.status = SiteCheck.Status.UNREACHABLE
    check.error = code[:40]
    check.findings = []
    check.counts = {}
    check.findings_hash = findings_hash([], error=code)
    check.checked_at = now


# Keep only the newest KEEP_CHECKS checks of a project.
def _prune(project):
    keep = list(SiteCheck.objects.filter(project=project).values_list("pk", flat=True)[:KEEP_CHECKS])
    SiteCheck.objects.filter(project=project).exclude(pk__in=keep).delete()


def panel(user, project, now=None):
    """What the owner's section of the project page needs: the gate state, the latest result and any limit."""
    access = access_for(user, project)
    wait = manual_wait(user, project, now) if access.ok else None
    latest = latest_done(project)
    return {
        "access": access,
        "state": access.state,
        "latest": latest,
        "count_lines": present.count_lines(latest.counts) if latest is not None else [],
        "wait_minutes": math.ceil(wait[1] / 60) if wait else 0,
        "wait_kind": wait[0] if wait else "",
    }
