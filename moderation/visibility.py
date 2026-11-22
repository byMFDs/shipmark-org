"""What the public sees: suspended and banned people are hidden the same way.

Who and what the public may see. A suspended user and a user with an active ban are hidden the same way:
their profile and projects are 404 and they are left out of every list. Removed, hidden and draft projects are
not "published", so they are never public. The active ban is checked inside the query (no extra query)."""
from django.db.models import Exists, OuterRef

from .models import Sanction


def banned(outer="owner"):
    """Subquery: whether the person has an active ban.

    Exists() for an active ban of the user at OuterRef(outer). Use with ~ to keep the others."""
    return Exists(Sanction.objects.active().filter(kind=Sanction.Kind.BAN, user=OuterRef(outer)))


# People who are neither suspended nor banned.
def visible_users(queryset):
    return queryset.filter(is_suspended=False).filter(~banned("pk"))


def visible_owner(queryset, owner="owner"):
    """Filter records whose owner is visible.

    Filter any queryset by its owner field path ("owner", "project__owner", ...)."""
    return queryset.filter(**{f"{owner}__is_suspended": False}).filter(~banned(owner))


# Whether the person is hidden from the public (suspended or banned).
def is_hidden_user(user):
    from accounts.roles import active_ban

    return bool(user.is_suspended or active_ban(user))
