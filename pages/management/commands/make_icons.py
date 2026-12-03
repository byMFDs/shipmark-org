"""The make_icons command: redraws the raster icons and the sharing picture.

Redraw the raster icons and the share image from the vector logo in static/brand/.

    python manage.py make_icons

Writes favicon.ico (16/32/48 px), favicon.png (32 px), apple-touch-icon.png (180 px), app-icon-512.png (512 px) and
og-default.png (1200×630).
"""
from django.conf import settings
from django.core.management.base import BaseCommand

from config import branding
from pages.brand_icons import app_icon_png, apple_touch_icon, favicon_ico, favicon_png, og_default_image


class Command(BaseCommand):
    """The make_icons command."""
    help = "Redraw the tab, touch and app icons and the share image from the vector logo."

    def handle(self, *args, **options):
        """Write the favicon, the touch icon, the app icon and the share image."""
        static_dir = settings.STATICFILES_DIRS[0]
        for name, data in ((branding.FAVICON_ICO, favicon_ico()), ("brand/favicon.png", favicon_png()),
                           (branding.APPLE_TOUCH_ICON, apple_touch_icon()), (branding.APP_ICON, app_icon_png()),
                           (branding.OG_DEFAULT_IMAGE, og_default_image())):
            (static_dir / name).write_bytes(data)
            self.stdout.write(f"Wrote static/{name} ({len(data)} bytes)")
