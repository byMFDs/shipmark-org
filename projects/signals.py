"""Підключає прибирання скриншотів та запис історії штампів."""
from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from verification.models import DomainVerification, RepoLink, UptimeCheck

from .models import Project, Screenshot


# Прибирає кешовані картки поширення після видалення проєкту чи профілю.
@receiver(post_delete, sender=Project)
@receiver(post_delete, sender=settings.AUTH_USER_MODEL)
def delete_share_images(sender, instance, using, **kwargs):
    from pages.og import remove_images

    namespace = "project" if sender is Project else "profile"
    pk = instance.pk
    transaction.on_commit(lambda: remove_images(namespace, pk), using=using)


# Прибирає збережені файли після видалення рядка.
@receiver(post_delete, sender=Screenshot)
def delete_screenshot_file(sender, instance, **kwargs):
    """Видаляє файл скриншота разом з рядком.

    Remove the file when a screenshot row goes away (also when a project is deleted)."""
    for field in (instance.image, instance.thumb):
        if field:
            storage, name = field.storage, field.name
            transaction.on_commit(lambda storage=storage, name=name: storage.delete(name))


# Записує підтвердження та втрати після збереження фактів перевірки.
@receiver(post_save, sender=RepoLink)
@receiver(post_save, sender=DomainVerification)
@receiver(post_save, sender=UptimeCheck)
@receiver(post_save, sender=Project)
@receiver(post_delete, sender=RepoLink)
@receiver(post_delete, sender=DomainVerification)
def track_hallmarks(sender, instance, using, created=None, raw=False, update_fields=None, origin=None, **kwargs):
    if raw or (origin is not None and getattr(origin, "model", type(origin)) is not sender):
        return
    if sender is Project and (created or (update_fields is not None and
                                           not {"repo_full_name", "live_url"}.intersection(update_fields))):
        return
    if (sender is DomainVerification and update_fields is not None
            and set(update_fields) <= {"last_error", "last_checked_at"}):
        return
    from .hallmark_history import record_hallmarks

    kinds = {Project: ("authored", "live", "steady"), RepoLink: ("authored",),
             DomainVerification: ("live", "steady"), UptimeCheck: ("steady",)}
    # Emails only for changes a check caused (a saved domain re-check or uptime check), not for the owner's edits
    # (a new live_url, a removed domain) or deletions.
    notify = created is not None and sender in (DomainVerification, UptimeCheck)
    record_hallmarks(instance.pk if sender is Project else instance.project_id, kinds[sender], using=using,
                     notify=notify)
