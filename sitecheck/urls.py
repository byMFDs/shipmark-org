"""Site check routes, under the owner's project address. Every one answers 404 while SITE_CHECKS_ENABLED is off."""
from django.urls import path

from . import views

app_name = "sitecheck"

urlpatterns = [
    path("u/<str:username>/<slug:slug>/site-check/", views.report, name="report"),
    path("u/<str:username>/<slug:slug>/site-check/run/", views.run, name="run"),
]
