"""Numbers for the insights page and widgets: this week versus last week, 12 weeks, a per-project breakdown.

All reads are aggregated queries over InsightCounter with a fixed number of queries per page (no N+1).
"""
from collections import defaultdict
from datetime import timedelta

from django.db.models import Sum
from django.utils import timezone

from projects.models import Project

from .models import InsightCounter
from .track import week_start

Kind = InsightCounter.Kind
KINDS = (Kind.PROFILE_VIEW, Kind.PROJECT_VIEW, Kind.LIVE_CLICK, Kind.CONTACT_CLICK)
PROJECT_KINDS = (Kind.PROJECT_VIEW, Kind.LIVE_CLICK)
HISTORY_WEEKS = 12
# How long counters are kept (prune_insights): two years of weeks.
KEEP_WEEKS = 104


# Change from last week: direction and percent; no division by zero.
def change(current, previous):
    """{"dir": "up" | "down" | "same" | "new" | "none", "pct": int}.

    "new": nothing last week, something this week (a percentage would be infinite). "none": zero both weeks."""
    if previous == 0:
        return {"dir": "new" if current else "none", "pct": 0}
    pct = round(abs(current - previous) * 100 / previous)
    if current == previous or pct == 0:
        return {"dir": "same", "pct": 0}
    return {"dir": "up" if current > previous else "down", "pct": pct}


# Mondays of the last n weeks, from the oldest to the current one.
def recent_weeks(now=None, count=HISTORY_WEEKS):
    current = week_start((now or timezone.now()).date())
    return [current - timedelta(weeks=n) for n in range(count - 1, -1, -1)]


# Totals by kind and week for a person (or one of their projects) for the given weeks; one query.
def _totals(owner, weeks, project=None, kinds=KINDS):
    rows = InsightCounter.objects.filter(owner=owner, week_start__in=weeks, kind__in=kinds)
    if project is not None:
        rows = rows.filter(project=project)
    totals = defaultdict(int)
    for row in rows.values("kind", "week_start").annotate(total=Sum("count")).order_by():
        totals[(row["kind"], row["week_start"])] = row["total"]
    return totals


# Four numbers for this week with the change from last week (or two for one project).
def week_summary(owner, now=None, project=None):
    """[{"kind", "label", "current", "previous", "change"}] for this ISO week against the one before."""
    this, last = recent_weeks(now, 2)[::-1]
    kinds = PROJECT_KINDS if project is not None else KINDS
    totals = _totals(owner, [this, last], project, kinds)
    return [{"kind": kind, "label": Kind(kind).label, "current": totals[(kind, this)],
             "previous": totals[(kind, last)], "change": change(totals[(kind, this)], totals[(kind, last)])}
            for kind in kinds]


# Views over 12 weeks for the chart and the table (profile + projects, or one project).
def history(owner, now=None, project=None):
    """One row per week, oldest first: {"week", "iso_week", "profile", "projects", "live", "contact", "views"}."""
    weeks = recent_weeks(now)
    totals = _totals(owner, weeks, project)
    rows = []
    for week in weeks:
        row = {"week": week, "iso_week": week.isocalendar().week,
               "profile": totals[(Kind.PROFILE_VIEW, week)], "projects": totals[(Kind.PROJECT_VIEW, week)],
               "live": totals[(Kind.LIVE_CLICK, week)], "contact": totals[(Kind.CONTACT_CLICK, week)]}
        row["views"] = row["profile"] + row["projects"]
        rows.append(row)
    return rows


# Geometry of a simple SVG bar chart (no libraries): bars and scale lines, no text inside the SVG.
def chart(rows, width=600, height=160, pad_top=6):
    """Bars of total views per week in a `width` x `height` viewBox. Text (week labels, the scale) is HTML next to
    the SVG, so it keeps its size on a phone; 12 equal columns line the labels up with the bars."""
    peak = max((row["views"] for row in rows), default=0)
    top = _nice_top(peak)
    inner_h = height - pad_top
    step = width / max(1, len(rows))
    bar_w = round(step * 0.62, 1)
    bars = []
    for index, row in enumerate(rows):
        h = round(inner_h * row["views"] / top, 1) if top else 0
        if row["views"] and h < 2:
            h = 2  # a week with views is never invisible
        x = round(index * step + (step - bar_w) / 2, 1)
        # SVG attributes as plain strings: a localized "9,5" would be an invalid length in a comma-decimal language.
        bars.append({**row, "x": _num(x), "y": _num(height - h), "h": _num(h), "w": _num(bar_w),
                     "current": index == len(rows) - 1})
    lines = [_num(pad_top + inner_h * part / 2) for part in (0, 1)] if top else []
    return {"bars": bars, "lines": lines, "width": width, "height": height, "top": top, "half": top // 2 if top else 0,
            "peak": peak, "first": rows[0] if rows else None, "last": rows[-1] if rows else None}


# A number for an SVG attribute: a dot as the decimal sign whatever the page language.
def _num(value):
    return f"{value:.1f}".rstrip("0").rstrip(".")


# Round the top of the scale to a "nice" number (2, 4, 10, 20, 50, ...) so labels are whole numbers.
def _nice_top(peak):
    if peak <= 0:
        return 0
    for nice in (2, 4, 6, 10):
        if peak <= nice:
            return nice
    magnitude = 10 ** (len(str(int(peak))) - 1)
    for factor in (1, 2, 5, 10):
        if peak <= factor * magnitude:
            return int(factor * magnitude)
    return peak


# Per-project table: views and Visit live this week and last week, a 12-week total; two queries.
def per_project(owner, now=None):
    weeks = recent_weeks(now)
    this, last = weeks[-1], weeks[-2]
    projects = list(Project.objects.filter(owner=owner).exclude(status=Project.Status.REMOVED)
                    .only("pk", "name", "slug", "status", "owner_id").order_by("name", "pk"))
    totals = defaultdict(int)
    rows = (InsightCounter.objects.filter(owner=owner, project__isnull=False, week_start__in=weeks, kind__in=PROJECT_KINDS)
            .values("project_id", "kind", "week_start").annotate(total=Sum("count")).order_by())
    for row in rows:
        totals[(row["project_id"], row["kind"], row["week_start"])] += row["total"]
        totals[(row["project_id"], row["kind"], "all")] += row["total"]
    table = []
    for project in projects:
        views, before = totals[(project.pk, Kind.PROJECT_VIEW, this)], totals[(project.pk, Kind.PROJECT_VIEW, last)]
        table.append({"project": project, "views": views, "previous": before, "change": change(views, before),
                      "live": totals[(project.pk, Kind.LIVE_CLICK, this)],
                      "views_12": totals[(project.pk, Kind.PROJECT_VIEW, "all")],
                      "live_12": totals[(project.pk, Kind.LIVE_CLICK, "all")]})
    return table


# The compact widget "This week: N profile views (+x%)"; one query.
def week_widget(owner, now=None):
    this, last = recent_weeks(now, 2)[::-1]
    totals = _totals(owner, [this, last], kinds=(Kind.PROFILE_VIEW,))
    current, previous = totals[(Kind.PROFILE_VIEW, this)], totals[(Kind.PROFILE_VIEW, last)]
    return {"views": current, "change": change(current, previous)}


# Whether the person ever had an event (otherwise we show the empty state).
def has_any(owner):
    return InsightCounter.objects.filter(owner=owner).exists()


# Delete counters older than KEEP_WEEKS weeks; return the count.
def prune(now=None, keep_weeks=KEEP_WEEKS):
    cutoff = week_start((now or timezone.now()).date()) - timedelta(weeks=keep_weeks)
    deleted, _ = InsightCounter.objects.filter(week_start__lt=cutoff).delete()
    return deleted
