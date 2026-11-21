"""Whether a person has Pro right now (read only by `accounts.features.can_use`; nothing else checks the plan).

With billing off the answer is "no" without a query. With billing on: one query per person per request, kept on the
user object, so a page that asks several times (profile, badge, settings) pays once.
"""
from django.db.models import Exists, OuterRef
from django.utils import timezone

from . import flags
from .models import Subscription, granting_q

_CACHE = "_billing_pro_subscription"


# The subscription that gives the person Pro now, or None (always None without the flag).
def pro_subscription(user):
    if not flags.enabled() or not getattr(user, "is_authenticated", False) or not getattr(user, "pk", None):
        return None
    if not hasattr(user, _CACHE):
        now = timezone.now()
        setattr(user, _CACHE, Subscription.objects.filter(granting_q(now), user=user).order_by("-started_at").first())
    return getattr(user, _CACHE)


# Whether the person has Pro.
def is_pro(user):
    return pro_subscription(user) is not None


# Forget the saved answer (after the subscription changes in the same request).
def forget(user):
    if hasattr(user, _CACHE):
        delattr(user, _CACHE)


# Expression for a query over many people: True if the person at `user_ref` has Pro (admin, lists).
def holders_exists(user_ref="pk"):
    if not flags.enabled():
        return None
    return Exists(Subscription.objects.filter(granting_q(timezone.now()), user=OuterRef(user_ref)))
