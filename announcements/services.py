"""Which announcement a person should see on this page load, and recording that they saw it."""
from django.db import IntegrityError, transaction
from django.db.models import F

from .models import Announcement, AnnouncementView

# Pages where a window would get in the way: signing in, accepting the terms, the GitHub round trip.
SKIP_PREFIXES = ("/login/", "/logout/", "/signup/", "/accounts/", "/terms/accept/", "/billing/fake/")


# The announcement that is live now, or None: one indexed query per page (the production cache is the database too,
# so caching would not save a query, and the answer is always exact to the second).
def current():
    return Announcement.objects.live().order_by("-created_at", "-pk").first()


# The announcement to put into this page for this request, or None.
def for_request(request):
    if request is None or request.path.startswith(SKIP_PREFIXES):
        return None
    announcement = current()
    if announcement is None:
        return None
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        if AnnouncementView.objects.filter(announcement=announcement, user=user).exists():
            return None
    return announcement


# Record that the person saw the announcement: a row for a signed-in person, a counter for a guest.
def mark_seen(announcement, user):
    if user is not None and user.is_authenticated:
        try:
            with transaction.atomic():
                AnnouncementView.objects.get_or_create(announcement=announcement, user=user)
        except IntegrityError:
            pass  # two tabs at once: the other request already saved it
        return
    Announcement.objects.filter(pk=announcement.pk).update(guest_views=F("guest_views") + 1)
