"""Private S3 support attachments without browser addresses."""
from storages.backends.s3 import S3Storage


class PrivateS3Storage(S3Storage):
    """Attachments open only through the staff download view."""

    # Refuse to build a public URL for a private attachment.
    def url(self, name, *args, **kwargs):
        raise ValueError("Support attachments have no public URL; staff download them through the admin.")
