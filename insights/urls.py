"""Insights routes: the view beacon and the owner's page."""
from django.urls import path

from . import views

app_name = "insights"

urlpatterns = [
    path("i/view/<str:target>/<int:pk>/", views.beacon, name="beacon"),
    path("settings/insights/", views.insights_page, name="page"),
]
