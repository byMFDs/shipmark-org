"""Count weeks with launches and updates by ISO week in UTC."""
from collections import defaultdict
from datetime import UTC, datetime, time, timedelta

from django.core.cache import cache
from django.db.models import Case, DateTimeField, F, OuterRef, Q, Subquery, When
from django.db.models.functions import TruncWeek

from projects.models import BuildLogEntry, Project

WEEK = timedelta(weeks=1)


# Return the Monday date in UTC for a given moment.
def week_start(moment):
    day = moment.astimezone(UTC).date()
    return day - timedelta(days=day.weekday())


# Count consecutive weeks, leaving the current one open.
def streak(weeks, today):
    current = week_start(today)
    if current not in weeks:
        current -= WEEK
    count = 0
    while current in weeks:
        count += 1
        current -= WEEK
    return count


# Prepare cells with the ISO week number for the profile.
def last_weeks(weeks, today, length=13):
    current = week_start(today)
    days = (current - offset * WEEK for offset in reversed(range(length)))
    return [(day.isocalendar().week, day in weeks) for day in days]


# Build the cache key of one profile's facts.
def cache_key(user_id):
    return f"shipweek:v1:{user_id}"


# Return one profile's weeks from the cache, or collect them from the database.
def shipped_weeks(user_id):
    key = cache_key(user_id)
    weeks = cache.get(key)
    if weeks is None:
        published = Project.objects.filter(owner_id=user_id, status=Project.Status.PUBLISHED)
        weeks = weeks_from_projects(published).get(user_id, frozenset())
        cache.set(key, weeks, timeout=300)
    return weeks


# Group the database facts by project from the given selection.
def weeks_from_projects(published):
    launches = (published.filter(launched_at__isnull=False).order_by()
                .annotate(week=TruncWeek("launched_at", output_field=DateTimeField(), tzinfo=UTC))
                .values_list("owner_id", "week"))
    logs = (BuildLogEntry.objects.filter(project__in=published).order_by()
            .annotate(builder=F("project__owner_id"),
                      week=TruncWeek("created_at", output_field=DateTimeField(), tzinfo=UTC))
            .values_list("builder", "week"))
    observed = defaultdict(set)
    for pk, moment in launches.union(logs):
        observed[pk].add(week_start(moment))
    return {pk: frozenset(weeks) for pk, weeks in observed.items()}


# Pick visible launches and updates of the current ISO week, one per project.
def shipped_this_week(user, now, limit=6):
    from social.queries import project_rows, published_projects

    monday = week_start(now)
    start = datetime.combine(monday, time.min, UTC)
    end = start + WEEK
    launched = Q(launched_at__gte=start, launched_at__lt=end)
    latest = BuildLogEntry.objects.filter(
        project=OuterRef("pk"), created_at__gte=start, created_at__lt=end,
    ).order_by("-created_at", "-pk").values("created_at")[:1]
    projects = project_rows(published_projects(), user).annotate(week_update=Subquery(latest)).filter(
        launched | Q(week_update__isnull=False),
    ).annotate(
        week_event_at=Case(When(launched, then=F("launched_at")), default=F("week_update")),
        week_launched=Case(When(launched, then=True), default=False),
    ).order_by("-week_event_at", "-pk")
    return monday.isocalendar().week, list(projects[:limit])
