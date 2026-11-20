"""Рахує тижні публікацій та оновлень за ISO в UTC."""
from collections import defaultdict
from datetime import UTC, timedelta

from django.core.cache import cache
from django.db.models import DateTimeField, F
from django.db.models.functions import TruncWeek

from projects.models import BuildLogEntry, Project

WEEK = timedelta(weeks=1)


# Повертає дату понеділка в UTC для заданого моменту.
def week_start(moment):
    day = moment.astimezone(UTC).date()
    return day - timedelta(days=day.weekday())


# Рахує послідовні тижні, залишаючи поточний відкритим.
def streak(weeks, today):
    current = week_start(today)
    if current not in weeks:
        current -= WEEK
    count = 0
    while current in weeks:
        count += 1
        current -= WEEK
    return count


# Готує клітинки з номером ISO-тижня для профілю.
def last_weeks(weeks, today, length=13):
    current = week_start(today)
    days = (current - offset * WEEK for offset in reversed(range(length)))
    return [(day.isocalendar().week, day in weeks) for day in days]


# Формує ключ одного профілю для кешу фактів.
def cache_key(user_id):
    return f"shipweek:v1:{user_id}"


# Віддає з кешу тижні одного профілю або збирає їх з бази.
def shipped_weeks(user_id):
    key = cache_key(user_id)
    weeks = cache.get(key)
    if weeks is None:
        published = Project.objects.filter(owner_id=user_id, status=Project.Status.PUBLISHED)
        weeks = weeks_from_projects(published).get(user_id, frozenset())
        cache.set(key, weeks, timeout=300)
    return weeks


# Групує факти в базі за проєктами з переданої вибірки.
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
