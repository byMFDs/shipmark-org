"""Follow and like models."""
from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Follow(models.Model):
    """One person following another."""
    follower = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="following_set")
    following = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="follower_set")
    created_at = models.DateTimeField(auto_now_add=True)

    # A person follows another only once and never themselves.
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["follower", "following"], name="unique_follow_pair"),
            # Nobody follows themselves, even if a view forgets to check.
            models.CheckConstraint(condition=~Q(follower=F("following")), name="no_self_follow"),
        ]

    # A short label: who follows whom.
    def __str__(self):
        return f"{self.follower_id} -> {self.following_id}"


class Like(models.Model):
    """A like on a project."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="likes")
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True)

    # A person likes a project only once.
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "project"], name="unique_like_pair"),
        ]

    # A short label: who likes what.
    def __str__(self):
        return f"{self.user_id} likes {self.project_id}"
