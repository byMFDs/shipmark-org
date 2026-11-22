"""Admin for follows and likes (view only)."""
from django.contrib import admin

from moderation.adminbase import ReadOnlyModelAdmin

from .models import Follow, Like


@admin.register(Follow)
class FollowAdmin(ReadOnlyModelAdmin):
    """Follows in the admin."""
    list_display = ("follower", "following", "created_at")
    list_filter = ("created_at",)
    search_fields = ("follower__username", "following__username")
    list_select_related = ("follower", "following")


@admin.register(Like)
class LikeAdmin(ReadOnlyModelAdmin):
    """Likes in the admin."""
    list_display = ("user", "project", "created_at")
    list_filter = ("created_at",)
    search_fields = ("user__username", "project__name", "project__owner__username")
    list_select_related = ("user", "project", "project__owner")
