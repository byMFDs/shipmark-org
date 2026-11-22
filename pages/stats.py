"""The public "<n> verified projects" number in the header and the "who counts as a person" rule.

The site header shows "<n> verified projects" (header_stat): published projects of visible owners with at least one
earned hallmark, counted by compute_hallmarks (the one definition, DECISIONS §2.9), cached for 5 minutes and shown
only from PUBLIC_VERIFIED_COUNT_MIN up, so a young site shows nothing rather than a small number.

The old "<n> people joined" is gone from the header (upgrade part 2). count_people() stays as the one rule of who
counts as a person (the admin's test-data tools and their tests use it); it is not shown on the site.
"""
import math

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils.formats import number_format
from django.utils.translation import gettext, ngettext

from accounts.people import DEMO_DOMAIN, DEMO_PREFIX

CACHE_KEY = "stats:public_user_count"
CACHE_SECONDS = 60
VERIFIED_CACHE_KEY = "stats:verified_projects"
VERIFIED_CACHE_SECONDS = 300
EXACT_UP_TO = 99_999


def count_people():
    """How many people joined (the rule lives in one place; the site does not show it).

    How many people have joined: the rule, in one place.

    Counted: every account row that exists (a deleted account is gone from the table) and is active
    (`is_active`; Django's flag for an account that may sign in). Not counted: system accounts that are not
    people (`is_system_account`, today the official account that publishes news), and the demo accounts of seed_community
    (`demo-…` with an @example.invalid address). Suspended and banned people still count: they did join. Nothing
    is added or estimated; the number moves only when accounts are created or deleted.
    """
    people = get_user_model().objects.filter(is_active=True).exclude(is_system_account=True)
    return people.exclude(username__startswith=DEMO_PREFIX, email__endswith=DEMO_DOMAIN).count()


def public_user_count():
    """The same number, cached for 60 seconds.

    count_people(), cached for 60 seconds (accounts/signals.py drops the cache when an account is added or removed)."""
    value = cache.get(CACHE_KEY)
    if value is None:
        value = count_people()
        cache.set(CACHE_KEY, value, CACHE_SECONDS)
    return value


def count_verified_projects():
    """How many published projects have at least one earned mark.

    Published projects of visible owners (social.queries.published_projects) with at least one earned hallmark.
    Hallmarks come from compute_hallmarks, loaded like a list page: one query for the projects with their repo link
    and uptime counts, one for the domain rows, per chunk of 500 (no query per project). Steady needs Domain verified,
    so "at least one" is in practice Repo owner or Domain verified."""
    from social.queries import published_projects  # here: social imports accounts, which imports this module
    from verification.uptime import with_uptime

    rows = with_uptime(published_projects().select_related("repo_link").prefetch_related("domain_verifications"))
    return sum(1 for project in rows.iterator(chunk_size=500) if project.hallmarks.earned_count)


def public_verified_count():
    """The same number, cached for 5 minutes (checks change daily, not every second)."""
    value = cache.get(VERIFIED_CACHE_KEY)
    if value is None:
        value = count_verified_projects()
        cache.set(VERIFIED_CACHE_KEY, value, VERIFIED_CACHE_SECONDS)
    return value


def format_count(value):
    """A number for display, with digit grouping or shortened.

    Exact with the language's digit grouping up to 99,999 ("12,480", "12 480"); compact above, rounded down so
    the number is never larger than the truth ("128K", "1.2M")."""
    if value <= EXACT_UP_TO:
        return number_format(value, force_grouping=True)
    if value < 1_000_000:
        return gettext("%(n)sK") % {"n": number_format(value // 1000, force_grouping=True)}
    millions = math.floor(value / 100_000) / 10 if value < 10_000_000 else value // 1_000_000
    decimals = 1 if isinstance(millions, float) and millions % 1 else 0
    return gettext("%(n)sM") % {"n": number_format(millions, decimal_pos=decimals, force_grouping=True)}


def header_stat():
    """Data for the header ("<n> verified projects"), or None if showing is off or the number is still small.

    {value, text, before, after, exact, animate} for includes/user_count.html, or None when the stat is switched off
    (PUBLIC_HEADER_STAT_ENABLED, off in the test run) or the number is below PUBLIC_VERIFIED_COUNT_MIN."""
    if not settings.PUBLIC_HEADER_STAT_ENABLED:
        return None
    value = public_verified_count()
    if value < max(1, settings.PUBLIC_VERIFIED_COUNT_MIN):
        return None
    text = format_count(value)
    sentence = ngettext("%(count)s verified project", "%(count)s verified projects", value)
    before, _sep, after = sentence.partition("%(count)s")
    exact = sentence.replace("%(count)s", number_format(value, force_grouping=True))
    return {"value": value, "text": text, "before": before, "after": after, "exact": exact,
            "animate": value <= EXACT_UP_TO}
