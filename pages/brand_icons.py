"""Raster icons from the vector logo: the tab and touch icons, the app icon and the sharing image.

Uses Pillow only. Every raster is drawn from the paths in static/brand/logo-mark.svg and logo.svg, so changing the
logo and running `python manage.py make_icons` redraws all of them.
The supported SVG paths use absolute M, L, H, V, Q, C and Z commands. Curves are sampled before supersampling.
"""
import io
import re
import xml.etree.ElementTree as ET

from django.contrib.staticfiles import finders
from PIL import Image, ImageChops, ImageDraw

from config import branding

INK = "#16150F"
PAPER = "#F2F0EB"
ACCENT = "#2B3DAE"
ICO_SIZES = (16, 32, 48)
TOUCH_SIZE = 180
APP_ICON_SIZE = 512
SCALE = 16
TILE_RADIUS = 0.225  # corner radius of the app tile, as a share of its side
MARK_SHARE = 0.60    # width of the S, as a share of the tile; the S is 25 of the 32 units of the mark box


def mark_path():
    """Read the mark outline from the single SVG source."""
    root = ET.parse(finders.find(branding.LOGO_MARK)).getroot()
    return root.find("{http://www.w3.org/2000/svg}path").get("d")


def polygons(d):
    """Turn SVG lines and curves into outlines for Pillow."""
    shapes, points = [], []
    x = y = 0.0
    for cmd, args in re.findall(r"([A-Za-z])([^A-Za-z]*)", d):
        if cmd not in "MLHVQCZ":
            raise ValueError(f"Unsupported SVG command: {cmd}")
        nums = [float(n) for n in re.findall(r"-?[0-9]+(?:[.][0-9]+)?", args)]
        if cmd == "Z":
            if points:
                shapes.append(points)
            points = []
            continue
        step = {"M": 2, "L": 2, "H": 1, "V": 1, "Q": 4, "C": 6}[cmd]
        if not nums or len(nums) % step:
            raise ValueError("Incomplete SVG coordinates")
        for offset in range(0, len(nums), step):
            values = nums[offset:offset + step]
            if cmd == "M":
                if points:
                    shapes.append(points)
                x, y = values
                points = [(x, y)]
                cmd = "L"
            elif cmd in "LHV":
                x, y = values if cmd == "L" else (values[0], y) if cmd == "H" else (x, values[0])
                points.append((x, y))
            else:
                controls = [(x, y), *list(zip(values[::2], values[1::2]))]
                for index in range(1, 33):
                    t = index / 32
                    sampled = controls
                    while len(sampled) > 1:
                        sampled = [((1-t)*a[0]+t*b[0], (1-t)*a[1]+t*b[1])
                                   for a, b in zip(sampled, sampled[1:])]
                    points.append(sampled[0])
                x, y = values[-2:]
    if points:
        shapes.append(points)
    return shapes


def path_mask(d, size, factor, origin=(0, 0), scale=SCALE):
    """Draw an outline mask with holes and smoothed edges."""
    big = (size[0] * scale, size[1] * scale)
    mask = Image.new("L", big, 128)
    for shape in polygons(d):
        layer = Image.new("L", big)
        ImageDraw.Draw(layer).polygon(
            [((origin[0] + px * factor) * scale, (origin[1] + py * factor) * scale) for px, py in shape], fill=1)
        winding = sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(shape, [*shape[1:], shape[0]]))
        mask = ImageChops.add(mask, layer) if winding > 0 else ImageChops.subtract(mask, layer)
    # SVG's default nonzero fill preserves overlapping stems and cuts reverse-wound counters.
    return mask.point(lambda value: 255 if value != 128 else 0).resize(size, Image.Resampling.BOX)


# Draw the icon tile: the accent colour with the paper-coloured S in the middle. Rounded with transparent corners
# for tab and app icons; a full square (no transparency) for the iOS touch icon, which the phone rounds itself.
def icon_image(size, rounded=True):
    """Draw the tile at the given size from the mark path."""
    scale = max(2, min(SCALE, 2048 // size))
    big = size * scale
    tile = Image.new("L", (big, big), 0)
    ImageDraw.Draw(tile).rounded_rectangle((0, 0, big - 1, big - 1), radius=round(big * TILE_RADIUS) if rounded else 0, fill=255)
    image = Image.new("RGB", (size, size), ACCENT)
    factor = size * MARK_SHARE / 25
    origin = (size - 32 * factor) / 2
    image.paste(PAPER, (0, 0, size, size), path_mask(mark_path(), (size, size), factor, origin=(origin, origin), scale=scale))
    if rounded:
        image.putalpha(tile.resize((size, size), Image.Resampling.BOX))
    return image


# Export a 32-pixel PNG favicon with transparent corners.
def favicon_png():
    """Export a 32-pixel PNG favicon with transparent corners."""
    out = io.BytesIO()
    icon_image(32).save(out, format="PNG", optimize=True)
    return out.getvalue()


# Export the favicon as an ICO in three sizes.
def favicon_ico():
    """Export the favicon as an ICO in three sizes."""
    images = [icon_image(size) for size in ICO_SIZES]
    out = io.BytesIO()
    images[-1].save(out, format="ICO", sizes=[(s, s) for s in ICO_SIZES], append_images=images[:-1])
    return out.getvalue()


# Export the iOS icon: a full square, because iOS rounds the corners itself.
def apple_touch_icon():
    """Export the iOS icon as a full square without transparency."""
    out = io.BytesIO()
    icon_image(TOUCH_SIZE, rounded=False).save(out, format="PNG", optimize=True)
    return out.getvalue()


# Export the square app icon (512 px, rounded corners) for stores, installs and manifests.
def app_icon_png():
    """Export the 512-pixel app icon."""
    out = io.BytesIO()
    icon_image(APP_ICON_SIZE).save(out, format="PNG", optimize=True)
    return out.getvalue()


# Export the 1200x630 sharing picture: the logo lockup in paper on ink.
def og_default_image():
    """Export the mark and the wordmark on a 1200×630 ink background."""
    image = Image.new("RGB", (1200, 630), INK)
    root = ET.parse(finders.find(branding.LOGO)).getroot()
    _, _, width, height = [float(n) for n in root.get("viewBox").split()]
    factor = 7.2
    size = (round(width * factor), round(height * factor))
    logo = Image.new("RGB", size, INK)
    for path in root.findall("{http://www.w3.org/2000/svg}path"):
        logo.paste(PAPER, (0, 0, *size), path_mask(path.get("d"), size, factor, scale=3))
    image.paste(logo, ((1200 - size[0]) // 2, (630 - size[1]) // 2))
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=True)
    return out.getvalue()
