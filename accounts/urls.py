"""Маршрути акаунта: налаштування, експорт, видалення, умови, профіль."""
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("settings/", views.settings_page, name="settings"),
    path("settings/dismiss-completion/", views.dismiss_completion, name="dismiss_completion"),
    path("settings/export/", views.export_data, name="export"),
    path("settings/delete/", views.delete_account_page, name="delete"),
    path("settings/portfolio/", views.portfolio, name="portfolio"),
    path("terms/accept/", views.accept_terms, name="accept_terms"),
    path("contact/<str:username>/", views.contact_redirect, name="contact"),
    path("u/<str:username>/", views.profile, name="profile"),
    path("u/<str:username>/og/<slug:digest>.png", views.share_image, name="share_image"),
]
