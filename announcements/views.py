"""The single endpoint of announcements: "I saw it" from the window's script."""
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST

from config.ratelimit import is_limited
from support.antispam import client_ip, ip_key

from . import services
from .models import Announcement


# Record a view of a live announcement (CSRF-protected POST); always 204, nothing to show.
@require_POST
def seen(request, pk):
    announcement = get_object_or_404(Announcement, pk=pk)
    if not announcement.is_live():
        return HttpResponse(status=204)
    if request.user.is_authenticated:
        services.mark_seen(announcement, request.user)
    elif not is_limited("announcement_seen", ip_key(client_ip(request)), limit=30, window=3600):
        services.mark_seen(announcement, None)  # only a counter: guests remember the window in their browser
    return HttpResponse(status=204)
