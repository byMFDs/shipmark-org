"""Маршрути пошти: налаштування, відписка, підтвердження адреси, вебхуки провайдера (лише із секретом)."""
from django.conf import settings
from django.urls import include, path

from . import views

app_name = "emails"

urlpatterns = [
    path("settings/notifications/", views.notifications, name="settings"),
    path("email/unsubscribe/<str:token>/", views.unsubscribe, name="unsubscribe"),
    path("email/unsubscribe/<str:token>/one-click/", views.unsubscribe_one_click, name="unsubscribe_one_click"),
    path("email/confirm/<str:token>/", views.confirm, name="confirm"),
]

# Bounce and complaint webhooks (anymail): /email/webhooks/<provider>/tracking/, basic auth with
# ANYMAIL_WEBHOOK_SECRET. Without the secret the routes do not exist.
if settings.ANYMAIL_WEBHOOK_SECRET:
    urlpatterns.append(path("email/webhooks/", include("anymail.urls")))
