"""The weekly digest "Your week on Shipmark · Week N" and the daily summary of new followers.

The digest covers the ISO week that just ended (Monday 00:00 UTC to Monday 00:00 UTC). `send_weekly_digest` runs
daily (Heroku Scheduler has no weekly job): it works from Monday to Wednesday, so a failed Monday run is caught up,
and DigestLog's unique (user, week) makes a second run a no-op. A person with nothing personal to read gets no email
(a "skipped" log row keeps the command from looking again).
"""
import logging
from datetime import UTC, datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Q
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.shipweek import shipped_weeks, streak, week_start
from config.site import absolute_url
from insights import stats
from moderation.visibility import visible_users
from projects.models import BuildLogEntry, HallmarkRecord
from social.models import Follow
from social.queries import published_projects

from . import prefs as mail_prefs
from .models import DigestLog, EmailOutbox, EmailPreferences
from .outbox import enqueue

logger = logging.getLogger(__name__)

Kind = EmailOutbox.Kind
WEEK = timedelta(weeks=1)
# Digest runs on Monday; Tuesday and Wednesday only catch up a missed run.
LAST_DIGEST_WEEKDAY = 2
FOLLOWED_SHOWN = 5
FEATURED_SHOWN = 3
# One follower summary a day: a run less than this after the previous summary waits (daily runs drift a little).
FOLLOWERS_EVERY = timedelta(hours=20)
FOLLOWER_NAMES = 5


# Week boundaries in UTC: (start, end).
def week_bounds(monday):
    start = datetime.combine(monday, time.min, UTC)
    return start, start + WEEK


# A project as an email line: name, author, absolute address.
def _project_line(project):
    return {"name": project.name, "owner": project.owner.display_name or project.owner.username,
            "url": absolute_url(project.get_absolute_url())}


# Collect the digest content for the week starting `monday`; None if there is nothing to say.
def digest_context(user, monday, now=None):
    """Everything the digest of `monday`'s week says to `user`, or None when there is nothing personal to say."""
    now = now or timezone.now()
    start, end = week_bounds(monday)
    summary = stats.week_summary(user, now=start + timedelta(days=3))
    weeks = shipped_weeks(user.pk)
    current_streak = streak(weeks, now)
    records = (HallmarkRecord.objects.filter(project__owner=user)
               .filter(Q(first_earned_at__gte=start, first_earned_at__lt=end) | Q(lost_at__gte=start, lost_at__lt=end))
               .select_related("project").order_by("project__name", "kind"))
    earned, lost = [], []
    for record in records:
        line = {"kind": record.kind, "project": record.project.name,
                "url": absolute_url(record.project.get_absolute_url())}
        if record.lost_at and start <= record.lost_at < end:
            lost.append(line)
        elif start <= record.first_earned_at < end:
            earned.append(line)
    followers = visible_users(User.objects.filter(
        following_set__following=user, following_set__created_at__gte=start, following_set__created_at__lt=end,
    )).count()
    following = Follow.objects.filter(follower=user).values("following")
    logs = BuildLogEntry.objects.filter(project=OuterRef("pk"), created_at__gte=start, created_at__lt=end)
    shipped = list(published_projects().filter(owner__in=following).select_related("owner")
                   .filter(Q(launched_at__gte=start, launched_at__lt=end) | Exists(logs))
                   .order_by("-launched_at", "-pk")[:FOLLOWED_SHOWN])
    featured = list(published_projects().filter(featured_at__gte=start, featured_at__lt=end)
                    .select_related("owner").order_by("-featured_at")[:FEATURED_SHOWN])
    activity = any(row["current"] for row in summary)
    if not (activity or current_streak or earned or lost or followers or shipped):
        return None
    return {
        "week_number": monday.isocalendar().week,
        "week_start": monday,
        "week_end": monday + timedelta(days=6),
        "summary": summary,
        "has_activity": activity,
        "streak": current_streak,
        "shipped_this_week": week_start(now) in weeks,
        "earned": earned,
        "lost": lost,
        "followers": followers,
        "shipped": [_project_line(p) for p in shipped],
        "featured": [_project_line(p) for p in featured],
        "insights_url": absolute_url(reverse("insights:page")),
        "new_project_url": absolute_url(reverse("projects:new")),
    }


# Whether today is a digest day (Monday to Wednesday; Wednesday is the last chance to catch up).
def is_digest_day(now):
    return now.weekday() <= LAST_DIGEST_WEEKDAY


# Queue digests for the week that just ended; return the counters.
def queue_digests(now=None, force=False):
    """Queue last week's digest for everyone who opted in. Returns {"queued", "skipped", "done_before"}."""
    now = now or timezone.now()
    counts = {"queued": 0, "skipped": 0, "done_before": 0}
    if not mail_prefs.enabled() or not (force or is_digest_day(now)):
        return counts
    monday = week_start(now) - WEEK
    rows = (EmailPreferences.objects.filter(digest=True).select_related("user")
            .exclude(user__digest_logs__week_start=monday).order_by("pk"))
    for prefs in rows.iterator(chunk_size=200):
        user = prefs.user
        try:
            with transaction.atomic():
                log = DigestLog.objects.create(user=user, week_start=monday, status=DigestLog.Status.SKIPPED)
                context = digest_context(user, monday, now) if mail_prefs.recipient(user, "digest", prefs) else None
                if context and enqueue(user, Kind.DIGEST, context):
                    log.status = DigestLog.Status.QUEUED
                    log.save(update_fields=["status"])
                    counts["queued"] += 1
                else:
                    counts["skipped"] += 1
        except IntegrityError:
            counts["done_before"] += 1
        except Exception as error:  # noqa: BLE001 - one person's data must not stop everyone's digest
            logger.error("digest for user %s failed: %s", user.pk, type(error).__name__)
    return counts


# Daily summary of new followers (at most one email a day).
def queue_follower_summaries(now=None):
    """One email a day at most, listing people who followed since the last summary (or the last 24 hours)."""
    now = now or timezone.now()
    counts = {"queued": 0}
    if not mail_prefs.enabled():
        return counts
    recent = EmailOutbox.objects.filter(user=OuterRef("user"), kind=Kind.FOLLOWERS, created_at__gte=now - FOLLOWERS_EVERY)
    rows = (EmailPreferences.objects.filter(new_followers=True).filter(~Exists(recent))
            .select_related("user").order_by("pk"))
    for prefs in rows.iterator(chunk_size=200):
        user = prefs.user
        try:
            last = (EmailOutbox.objects.filter(user=user, kind=Kind.FOLLOWERS).order_by("-created_at")
                    .values_list("created_at", flat=True).first())
            # Since the previous summary (at most a week back), or the last 24 hours for the first one.
            since = max(last, now - timedelta(days=7)) if last else now - timedelta(hours=24)
            people = list(visible_users(User.objects.filter(
                following_set__following=user, following_set__created_at__gte=since))
                .order_by("-following_set__created_at")[:FOLLOWER_NAMES + 1])
            if not people:
                continue
            total = visible_users(User.objects.filter(following_set__following=user,
                                                       following_set__created_at__gte=since)).count()
            context = {
                "followers": [{"name": p.display_name or p.username, "username": p.username,
                               "url": absolute_url(reverse("accounts:profile", args=[p.username]))} for p in people[:FOLLOWER_NAMES]],
                "total": total, "more": max(0, total - FOLLOWER_NAMES),
                "profile_url": absolute_url(reverse("accounts:profile", args=[user.username])),
            }
            if enqueue(user, Kind.FOLLOWERS, context):
                counts["queued"] += 1
        except Exception as error:  # noqa: BLE001
            logger.error("follower summary for user %s failed: %s", user.pk, type(error).__name__)
    return counts
