"""Delete a stored announcement picture together with its announcement."""
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Announcement


# Delete the picture file when an announcement is deleted (in the admin or in bulk).
@receiver(post_delete, sender=Announcement)
def delete_picture(sender, instance, **kwargs):
    if instance.image:
        instance.image.delete(save=False)
