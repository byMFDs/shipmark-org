"""Routes of announcements."""
from django.urls import path

from . import views

app_name = "announcements"

urlpatterns = [
    path("announcements/<int:pk>/seen/", views.seen, name="seen"),
]
