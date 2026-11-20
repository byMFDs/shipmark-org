"""Перевіряє генерацію, кеш і запасне зображення для поширення."""
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit

from django.test import TestCase
from PIL import Image

from accounts.deletion import delete_account
from projects.tests import make_project, make_user

from . import og


# Відкриває картинки за адресою з HTML та перевіряє публічність.
class ShareImageTests(TestCase):
    # Готує окремий каталог для файлів одного тесту.
    def setUp(self):
        media = TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.enterContext(self.settings(MEDIA_ROOT=media.name))
        self.media = Path(media.name)
        self.owner = make_user("builder", display_name="Олена", headline="Будую невеликі інструменти")
        self.project = make_project(self.owner, name="Щ" * 80)
        self.project.tagline = "Довгий підпис " * 8
        self.project.save(update_fields=["tagline"])

    # Читає канонічний шлях PNG з публічної сторінки.
    def image_path(self, url):
        response = self.client.get(url)
        return urlsplit(response.context["share_image_url"]).path

    # Читає PNG із потокової відповіді та повертає розмір.
    def dimensions(self, path):
        response = self.client.get(path)
        self.assertEqual(response["Content-Type"], "image/png")
        with Image.open(io.BytesIO(b"".join(response.streaming_content))) as image:
            return image.size

    # Малює довгу кириличну назву, кешує PNG і змінює адресу після редагування.
    def test_long_cyrillic_content_cache_and_revision(self):
        path = self.image_path(self.project.get_absolute_url())
        self.assertRegex(path, r"/og/[a-f0-9]{32}\.png$")
        with patch("pages.og.render_png", wraps=og.render_png) as render:
            self.assertEqual(self.dimensions(path), (1200, 630))
            self.assertEqual(self.dimensions(path), (1200, 630))
            self.assertEqual(render.call_count, 1)
        self.project.tagline = "Оновлено · <script>"
        self.project.save(update_fields=["tagline"])
        new_path = self.image_path(self.project.get_absolute_url())
        self.assertNotEqual(path, new_path)
        self.assertEqual(self.dimensions(new_path), (1200, 630))

    # Використовує стандартний PNG після помилки й віддає справжній PNG для профілю.
    def test_storage_failure_and_profile(self):
        path = self.image_path("/u/builder/")
        with patch("pages.og.default_storage.exists", side_effect=OSError("offline")), self.assertLogs("pages.og"):
            self.assertEqual(self.dimensions(path), (1200, 630))
            self.assertEqual(self.client.get("/u/builder/").status_code, 200)
        self.assertEqual(self.dimensions(path), (1200, 630))

    # Після приховування PNG недоступний, а видалення прибирає файли обох об’єктів.
    def test_hidden_image_and_account_cleanup(self):
        public = self.image_path(self.project.get_absolute_url())
        self.dimensions(public)
        self.dimensions(self.image_path("/u/builder/"))
        self.assertEqual(len(list(self.media.rglob("*.png"))), 2)
        self.project.status = self.project.Status.HIDDEN
        self.project.save(update_fields=["status"])
        self.assertEqual(self.client.get(public).status_code, 404)
        with self.captureOnCommitCallbacks(execute=True):
            delete_account(self.owner)
        self.assertFalse(list(self.media.rglob("*.png")))
