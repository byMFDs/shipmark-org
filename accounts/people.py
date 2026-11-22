"""Directory of public profiles, filters and batch counting of proof."""
import hashlib
import hmac
from collections import defaultdict

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Max, Prefetch, Q, prefetch_related_objects
from django.utils import timezone

from config.ratelimit import is_limited
from moderation.visibility import visible_users
from projects.models import Project, Tag
from social.models import Follow
from support.antispam import client_ip
from verification.uptime import with_uptime

from .contact import public_contact
from .models import User
from .shipweek import streak, weeks_from_projects

MIN_LENGTH = 2
PER_PAGE = 20
# Demo people of `seed_community` (DEBUG only): both marks, as that command defines them.
DEMO_PREFIX, DEMO_DOMAIN = "demo-", "@example.invalid"
# Searches per visitor and window. Generous for a person, tight for a script that walks the alphabet.
RATE_LIMIT_USER = 60
RATE_LIMIT_ANON = 30
RATE_WINDOW = 600

HIRE_STATUSES = (User.Status.OPEN_TO_WORK, User.Status.AVAILABLE_FOR_FREELANCE)
ROW_FIELDS = ("pk", "username", "display_name", "headline", "avatar", "status",
              "specialization", "contact_url", "date_joined", "last_login")


# Normalise a name or login for search.
def clean_query(raw):
    return (raw or "").strip().removeprefix("@").strip()[:100]


# Check the minimum length of a search query.
def query_problem(query):
    return "short" if len(query) < MIN_LENGTH else ""


# Pick active people with public profiles.
def searchable_people():
    people = visible_users(get_user_model().objects.filter(is_active=True, is_system_account=False))
    return people.exclude(username__startswith=DEMO_PREFIX, email__endswith=DEMO_DOMAIN)


# Accept only supported filter values.
def clean_filters(data):
    status, specialization = data.get("status", ""), data.get("specialization", "")
    return {
        "hire": data.get("hire") == "1",
        "status": status if status in User.Status.values else "",
        "specialization": specialization if specialization in User.Specialization.values else "",
        "skill": data.get("skill", "")[:50].strip(),
        "verified": data.get("verified") == "1",
        "sort": "newest" if data.get("sort") == "newest" else "",
    }


# Add proof and activity to all candidates, whatever the page.
def attach_activity(people, projects, now):
    counts = defaultdict(int)
    verified = defaultdict(int)
    hallmarks = defaultdict(int)
    kinds = defaultdict(set)
    activity = dict(projects.order_by().values("owner_id").annotate(
        latest=Max("log_entries__created_at"),
    ).values_list("owner_id", "latest"))
    evidence = with_uptime(projects.order_by().select_related("repo_link").prefetch_related("domain_verifications"), now)
    for project in evidence.iterator(chunk_size=500):
        pk = project.owner_id
        earned = {mark.kind for mark in project.hallmarks if mark.earned}
        counts[pk] += 1
        verified[pk] += bool(earned)
        hallmarks[pk] += len(earned)
        kinds[pk].update(earned)
        activity[pk] = max(filter(None, (activity.get(pk), project.updated_at, project.launched_at)))
    weeks = weeks_from_projects(projects)
    for person in people:
        pk = person.pk
        person.project_count = counts[pk]
        person.verified_count = verified[pk]
        person.hallmark_count = hallmarks[pk]
        person.stamp_kinds = [kind for kind in ("authored", "live", "steady") if kind in kinds[pk]]
        person.shipping_streak = streak(weeks.get(pk, ()), now)
        person.activity = max(filter(None, (person.date_joined, person.last_login, activity.get(pk))))


# Pick candidates, sort them and load the card data for the current page.
def directory(query, filters, page, viewer):
    builders = searchable_people()
    if query:
        builders = builders.filter(Q(username__icontains=query) | Q(display_name__icontains=query))
    else:
        builders = builders.exclude(status="", specialization="")
    if filters["hire"]:
        builders = builders.filter(status__in=HIRE_STATUSES)
    for field in ("status", "specialization"):
        if filters[field]:
            builders = builders.filter(**{field: filters[field]})
    if filters["skill"]:
        builders = builders.filter(skills__slug__iexact=filters["skill"])

    candidates = list(builders.only(*ROW_FIELDS).order_by("username"))
    if not candidates:
        return [], False
    projects = Project.objects.filter(owner__in=builders.order_by(), status=Project.Status.PUBLISHED)
    attach_activity(candidates, projects, timezone.now())
    if filters["verified"]:
        candidates = [person for person in candidates if person.verified_count]

    if filters["sort"] == "newest":
        candidates.sort(key=lambda p: p.date_joined, reverse=True)
    else:
        candidates.sort(key=lambda p: (p.status in HIRE_STATUSES, p.verified_count,
                                       p.shipping_streak, p.activity), reverse=True)
    start = (page - 1) * PER_PAGE
    rows = candidates[start:start + PER_PAGE]
    prefetch_related_objects(rows, "badges", Prefetch("skills", queryset=Tag.objects.order_by("name")[:5],
                                                   to_attr="card_skills"))
    followed = set()
    if rows and viewer.is_authenticated:
        followed = set(Follow.objects.filter(follower=viewer, following_id__in=[p.pk for p in rows])
                       .values_list("following_id", flat=True))
    for person in rows:
        person.followed = person.pk in followed
        person.contact = public_contact(person)
    return rows, len(candidates) > start + PER_PAGE


# Rate-limit key: the account id or a salted hash of the address.
def visitor_key(request):
    """Rate-limit key: the account id or a salted hash of the address.

    The account id, or a salted one-way hash of the address for anonymous visitors (a cache key only)."""
    if request.user.is_authenticated:
        return f"u:{request.user.pk}"
    digest = hmac.new(settings.SECRET_KEY.encode(), f"people-ip:{client_ip(request)}".encode(), hashlib.sha256)
    return f"ip:{digest.hexdigest()[:32]}"


# Count a search and say whether the limit is exceeded.
def search_limited(request):
    """Count a search and say whether the limit is exceeded.

    Counts this search; True once the visitor is over the limit for the window."""
    limit = RATE_LIMIT_USER if request.user.is_authenticated else RATE_LIMIT_ANON
    return is_limited("people_search", visitor_key(request), limit=limit, window=RATE_WINDOW)
