"""Private attachment storage: outside MEDIA_ROOT, no URL.

Private storage for support attachments: never under MEDIA_ROOT, never served by URL.

STORAGES["support"] (config/settings) selects the backend. On one server it is this class, a folder outside the
public media folder (settings.SUPPORT_ROOT, read on every use so tests and settings can change it). To move it to
S3-compatible storage, point STORAGES["support"] at a private bucket or prefix (docs/DEPLOY_NOTES.md); the code
only opens, saves and deletes files through `storages["support"]` and never asks for a URL.
"""
import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage, storages


class PrivateStorage(FileSystemStorage):
    """File storage without a public address."""
    # The storage folder, from the settings unless given.
    @property
    def base_location(self):
        return self._value_or_setting(self._location, settings.SUPPORT_ROOT)

    # The absolute storage folder.
    @property
    def location(self):
        return os.path.abspath(self.base_location)

    # Refuse to build a public URL for a private attachment.
    def url(self, name):
        raise ValueError("Support attachments have no public URL; staff download them through the admin.")


def private_storage():
    """Storage for the attachment field.

    The storage of the FileField. A function, so the migration does not freeze a backend into it."""
    return storages["support"]
