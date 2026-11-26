"""{% announcement_window %}: the announcement for this page load, or nothing."""
from django import template

from announcements import services

register = template.Library()


# Render the window for the live announcement this person has not seen yet (the script opens it on load).
@register.inclusion_tag("includes/announcement.html", takes_context=True)
def announcement_window(context):
    request = context.get("request")
    announcement = services.for_request(request)
    user = getattr(request, "user", None)
    return {"announcement": announcement, "csrf_token": context.get("csrf_token"),
            "signed_in": bool(user is not None and user.is_authenticated)}
