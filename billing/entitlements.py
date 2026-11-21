"""Чи має людина Pro саме зараз (читає лише `accounts.features.can_use`; ніхто інший не перевіряє тариф).

With billing off the answer is "no" without a query. With billing on: one query per person per request, kept on the
user object, so a page that asks several times (profile, badge, settings) pays once.
"""
from django.db.models import Exists, OuterRef
from django.utils import timezone

from . import flags
from .models import Subscription, granting_q

_CACHE = "_billing_pro_subscription"


# Підписка, що дає людині Pro зараз, або None (без прапорця — завжди None).
def pro_subscription(user):
    if not flags.enabled() or not getattr(user, "is_authenticated", False) or not getattr(user, "pk", None):
        return None
    if not hasattr(user, _CACHE):
        now = timezone.now()
        setattr(user, _CACHE, Subscription.objects.filter(granting_q(now), user=user).order_by("-started_at").first())
    return getattr(user, _CACHE)


# Чи є в людини Pro.
def is_pro(user):
    return pro_subscription(user) is not None


# Забуває збережену відповідь (після зміни підписки в тому самому запиті).
def forget(user):
    if hasattr(user, _CACHE):
        delattr(user, _CACHE)


# Вираз для запиту по багатьох людях: True, якщо людина за шляхом `user_ref` має Pro (адмінка, списки).
def holders_exists(user_ref="pk"):
    if not flags.enabled():
        return None
    return Exists(Subscription.objects.filter(granting_q(timezone.now()), user=OuterRef(user_ref)))
