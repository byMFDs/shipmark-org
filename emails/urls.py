"""Mail routes: settings, unsubscribe, address confirmation, provider webhooks (only with a secret)."""
from django.conf import settings
from django.urls import path

from . import views, webhooks

app_name = "emails"

urlpatterns = [
    path("settings/notifications/", views.notifications, name="settings"),
    path("email/unsubscribe/<str:token>/", views.unsubscribe, name="unsubscribe"),
    path("email/unsubscribe/<str:token>/one-click/", views.unsubscribe_one_click, name="unsubscribe_one_click"),
    path("email/confirm/<str:token>/", views.confirm, name="confirm"),
]

# Connect the bounce and complaint routes only when an access secret is set.
if settings.ANYMAIL_WEBHOOK_SECRET:
    urlpatterns.append(path("email/webhooks/<slug:provider>/tracking/", webhooks.tracking, name="tracking"))
