"""Remove profile files and refresh caches after account and publication changes."""
from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from projects.models import BuildLogEntry, Project

from .avatars import drop
from .models import User
from .shipweek import cache_key


# Remove profile files when a user is deleted.
@receiver(post_delete, sender=User)
def delete_picture_files(sender, instance, **kwargs):
    """Delete the avatar and cover from disk together with the account.

    Deleting an account removes its uploaded avatar and cover files too (privacy: nothing stays on disk)."""
    drop(instance.avatar)
    drop(instance.cover)


# Reset the cache of the public counter.
def _forget_people_count():
    from pages.stats import CACHE_KEY  # here: pages imports accounts

    cache.delete(CACHE_KEY)


# Refresh the counter cache when an account's visibility changes.
@receiver(post_save)
def people_count_on_save(sender, instance, created, update_fields=None, **kwargs):
    """A new or changed (activity) account resets the counter cache.

    A new account, or a save that may change is_active, drops the cached "<n> people joined" after the commit, so
    the header shows the real number at once instead of after the 60-second cache. Logins (last_login only) do not.
    Listens to every sender and keeps users only: proxies of User (the admin's test accounts) send their own class."""
    if not issubclass(sender, User):
        return
    if created or update_fields is None or "is_active" in update_fields:
        transaction.on_commit(_forget_people_count, robust=True)


# Refresh the counter cache after an account is deleted.
@receiver(post_delete)
def people_count_on_delete(sender, instance, **kwargs):
    """A deleted account resets the counter cache after the commit."""
    if not issubclass(sender, User):
        return
    transaction.on_commit(_forget_people_count, robust=True)


# Reset the weeks after a publication or a build log entry changes.
@receiver(post_save, sender=Project)
@receiver(post_delete, sender=Project)
@receiver(post_save, sender=BuildLogEntry)
@receiver(post_delete, sender=BuildLogEntry)
def forget_ship_weeks(sender, instance, using, raw=False, update_fields=None, origin=None, **kwargs):
    if sender is BuildLogEntry and origin is not None and getattr(origin, "model", type(origin)) is not sender:
        return
    if raw or (sender is Project and update_fields is not None and
               not {"owner", "owner_id", "status", "launched_at"}.intersection(update_fields)):
        return
    owner_id = instance.owner_id if sender is Project else instance.project.owner_id
    transaction.on_commit(lambda: cache.delete(cache_key(owner_id)), using=using, robust=True)
