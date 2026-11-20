"""Створює брендовані PNG для поширення публічних сторінок."""
import hashlib
import io
import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import FileResponse
from django.shortcuts import redirect
from django.templatetags.static import static
from django.urls import reverse
from django.utils.cache import patch_cache_control
from PIL import Image, ImageDraw, ImageFont

from config import branding
from config.site import absolute_url
from projects.badges import HALLMARK_LABELS, HALLMARK_ORDER, clean_text
from .brand_icons import mark_path, path_mask

logger = logging.getLogger(__name__)
SIZE = (1200, 630)
RENDER_VERSION = 2
FONT_PATH = Path(__file__).with_name("og_fonts") / "Manrope.ttf"
PAPER, INK, RULE, LIME = "#F3F6F7", "#071C1E", "#20383A", "#C7F36B"


# Тримає лише дані, які потрапляють у PNG або визначають його адресу.
@dataclass(frozen=True)
class ShareImage:
    title: str
    subtitle: str
    owner: str
    marks: tuple[str, ...]

    # Хеш змінюється разом із підписами, штампами та версією дизайну.
    @property
    def digest(self):
        data = json.dumps((RENDER_VERSION, branding.SITE_NAME, self.title, self.subtitle, self.owner, self.marks))
        return hashlib.sha256(data.encode()).hexdigest()[:32]


# Готує текст і штампи проєкту з чинних доказів.
def project_image(project):
    owner = project.owner
    return ShareImage(
        project.name, project.tagline, f"{owner.display_name or owner.username} · @{owner.username}"
        if owner.display_name and owner.display_name != owner.username else f"@{owner.username}",
        tuple(mark.kind for mark in project.hallmarks if mark.earned),
    )


# Готує дані профілю й об’єднує штампи всіх його видимих проєктів.
def profile_image(person, projects):
    earned = {mark.kind for project in projects for mark in project.hallmarks if mark.earned}
    return ShareImage(person.display_name or person.username, person.headline, f"@{person.username}",
                      tuple(kind for kind in HALLMARK_ORDER if kind in earned))


# Формує канонічний URL, який не залежить від тимчасового підпису сховища.
def image_url(route, image, *args):
    return absolute_url(reverse(route, args=[*args, image.digest]))


# Завантажує серверний Manrope з потрібним розміром і насиченістю.
@lru_cache(maxsize=8)
def _font(size, weight):
    font = ImageFont.truetype(str(FONT_PATH), size)
    font.set_variation_by_axes([weight])
    return font


# Розбиває текст за виміряною шириною, навіть коли в рядку немає пробілів.
def _lines(draw, text, font, width, maximum):
    remaining = clean_text(text)
    for index in range(maximum):
        if not remaining:
            return
        if draw.textlength(remaining, font=font) <= width:
            yield remaining
            return
        last = index == maximum - 1
        suffix = "…" if last else ""
        end = 1
        while end <= len(remaining) and draw.textlength(remaining[:end] + suffix, font=font) <= width:
            end += 1
        end = max(1, end - 1)
        word_end = remaining.rfind(" ", 0, end + 1)
        if word_end > end // 2:
            end = word_end
        yield remaining[:end].rstrip() + suffix
        remaining = remaining[end:].lstrip()


# Малює текст як символи й повертає наступну вертикальну позицію.
def _draw_lines(draw, text, x, y, font, width, maximum, step, fill):
    for line in _lines(draw, text, font, width, maximum):
        draw.text((x, y), line, font=font, fill=fill, anchor="lt")
        y += step
    return y


# Малює картинку 1200×630 із брендом, назвою, підписом і штампами.
def render_png(image):
    canvas = Image.new("RGB", SIZE, INK)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((34, 34, 1166, 596), radius=22, outline=RULE, width=2)
    canvas.paste(LIME, (72, 71, 112, 111), path_mask(mark_path(), (40, 40), 1.25, scale=4))
    draw.text((128, 90), branding.SITE_NAME, font=_font(28, 700), fill=PAPER, anchor="lm")
    draw.line((72, 141, 1128, 141), fill=RULE, width=2)

    y = _draw_lines(draw, image.title, 72, 183, _font(66, 700), 1056, 2, 84, PAPER)
    _draw_lines(draw, image.subtitle, 74, y + 10, _font(31, 500), 1048, 2, 42, PAPER)
    draw.line((72, 470, 1128, 470), fill=RULE, width=2)
    _draw_lines(draw, image.owner, 74, 527, _font(23, 600), 400, 1, 30, PAPER)

    right = 1128
    font = _font(20, 700)
    for kind in reversed(image.marks):
        label = HALLMARK_LABELS[kind]
        left = right - int(draw.textlength(label, font=font)) - 46
        draw.rounded_rectangle((left, 510, right, 558), radius=24, fill=LIME)
        draw.text(((left + right) / 2, 533), label, font=font, fill=INK, anchor="mm")
        right = left - 10
    output = io.BytesIO()
    canvas.save(output, "PNG", optimize=True)
    return output.getvalue()


# Віддає стандартну картинку навіть після помилки читання сховища.
def _fallback():
    try:
        handle = staticfiles_storage.open(branding.OG_DEFAULT_IMAGE, "rb")
    except (ValueError, OSError):
        source = finders.find(branding.OG_DEFAULT_IMAGE)
        if source is None:
            return redirect(static(branding.OG_DEFAULT_IMAGE))
        handle = open(source, "rb")
    return FileResponse(handle, content_type="image/png")


# Зберігає PNG під ключем від вмісту й віддає його зі стандартного сховища.
def serve_image(image, namespace, pk, digest):
    if digest != image.digest:
        return _fallback()
    key = f"og/{namespace}/{pk}/{digest}.png"
    try:
        if not default_storage.exists(key):
            saved = default_storage.save(key, ContentFile(render_png(image)))
            if saved != key:
                # A concurrent request already made the same content.
                default_storage.delete(saved)
        response = FileResponse(default_storage.open(key, "rb"), content_type="image/png")
        patch_cache_control(response, public=True, max_age=3600)
        return response
    except Exception:
        logger.exception("Could not serve Open Graph PNG for %s %s", namespace, pk)
        return _fallback()


# Прибирає всі згенеровані версії зображення після видалення об’єкта.
def remove_images(namespace, pk):
    path = f"og/{namespace}/{pk}"
    try:
        _directories, files = default_storage.listdir(path)
        for name in files:
            default_storage.delete(f"{path}/{name}")
    except FileNotFoundError:
        pass
    except Exception:
        logger.exception("Could not remove Open Graph PNGs for %s %s", namespace, pk)
