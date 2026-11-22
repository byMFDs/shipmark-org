"""Community signals: cleaning up picture files."""
from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import CommunityImage


@receiver(post_delete, sender=CommunityImage)
def delete_image_files(sender, instance, **kwargs):
    """Delete both files of a picture when its row disappears.

    Remove both files through the storage API when an image row goes away (also by cascade)."""
    for field in (instance.image, instance.thumb):
        if field:
            storage, name = field.storage, field.name
            transaction.on_commit(lambda storage=storage, name=name: storage.delete(name))
