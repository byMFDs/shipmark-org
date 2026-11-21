"""Теги шаблонів інтерфейсу: SVG, іконки, аватарки, марки, хедер і футер.

UI template tags: inline SVG, icons, avatars, hallmarks, site header and footer.

Load with {% load ui %}.
"""
import hashlib
import math
import re
from functools import lru_cache

from django import template
from django.conf import settings
from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import ManifestFilesMixin, staticfiles_storage
from django.templatetags.static import static
from django.urls import NoReverseMatch, reverse
from django.utils.formats import date_format
from django.utils import timezone
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe
from django.utils.timesince import timesince
from django.utils.translation import get_language, gettext
from django.utils.translation import gettext_lazy as _

from community import flags as community_flags
from config import branding
from config.site import absolute_url as site_absolute_url

register = template.Library()


# ---------- Inline SVG ----------

# Removed when inlining: XML prolog, comments, <title>, and <style> (inline SVG styles
# would apply to the whole page).
_SVG_JUNK = re.compile(r"<\?xml.*?\?>|<!--.*?-->|<title\b.*?</title>|<style\b.*?</style>", re.S)
_ROOT_ATTRS = re.compile(r'\s(?:role|aria-label|aria-hidden|class)="[^"]*"')


# Читає статичний SVG без зайвого.
def _read_svg(path):
    """Читає статичний SVG без зайвого."""
    full_path = finders.find(path)
    if not full_path:
        raise ValueError(f"Static SVG not found: {path}")
    with open(full_path, encoding="utf-8") as fh:
        return _SVG_JUNK.sub("", fh.read()).strip()


_read_svg_cached = lru_cache(maxsize=128)(_read_svg)


# Вставляє SVG у сторінку, щоб CSS міг його фарбувати.
@register.simple_tag
def inline_svg(path, css_class="", label=""):
    """Вставляє SVG у сторінку, щоб CSS міг його фарбувати.

    Paste a static SVG file into the page so CSS can color it (e.g. the logo in the header).

    Paths come from templates and branding.py only, never from users.
    """
    svg = _read_svg(path) if settings.DEBUG else _read_svg_cached(path)
    head, sep, rest = svg.partition(">")
    head = _ROOT_ATTRS.sub("", head)
    if css_class:
        head += f' class="{escape(css_class)}"'
    if label:
        head += f' role="img" aria-label="{escape(label)}"'
    else:
        head += ' aria-hidden="true" focusable="false"'
    return mark_safe(head + sep + rest)


# Іконка з static/icons.
@register.simple_tag
def icon(name, css_class="", label=""):
    """Іконка з static/icons; декоративна, якщо немає підпису.

    An icon from static/icons/<name>.svg. Decorative unless a label is given."""
    return inline_svg(f"icons/{name}.svg", f"icon {css_class}".strip(), label)


BADGE_SIZES = ("s", "m", "l")


# Бейджі після імені людини.
@register.inclusion_tag("includes/user_marks.html")
def user_marks(person, size="m"):
    """Бейджі після імені людини.

    Badges after a name: {% user_marks project.owner %} (size "s" in dense lists, "l" next to a big heading).
    One component for official and moderator marks: a button with a tooltip that opens the shared panel
    (includes/badge_popover.html, badges.js) with the real date the badge was granted. On lists prefetch
    "owner__badges" (no N+1)."""
    from accounts.roles import MODERATOR, OFFICIAL, badge_dates  # here: accounts imports this app's settings

    dates = badge_dates(person) if person is not None and not isinstance(person, dict) else {}
    marks = []
    for kind, glyph, label, since in (
        (OFFICIAL, "badge-official", gettext("Verified account"), gettext("Verified since %(date)s")),
        (MODERATOR, "badge-moderator", gettext("Moderator"), gettext("Verified since %(date)s")),
    ):
        if kind in dates:
            day = date_format(timezone.localtime(dates[kind]), "DATE_FORMAT")
            marks.append({"kind": kind, "glyph": glyph, "label": label, "since": since % {"date": day}})
    return {"marks": marks, "size": size if size in BADGE_SIZES else "m"}


# Спільна панель бейджів, одна на сторінку.
@register.inclusion_tag("includes/badge_popover.html", takes_context=True)
def badge_popover(context):
    """Спільна панель бейджів, одна на сторінку.

    The one panel the badges open, once per page (base.html)."""
    return {"brand": context.get("brand"), "how_url": _url("pages:how_proof_works")}


# Меню «Модерувати» на сторінках і картках.
@register.inclusion_tag("moderation/_menu.html", takes_context=True)
def moderate_menu(context, project=None, person=None, entry=None, thread=None, reply=None):
    """Меню «Модерувати» на сторінках і картках.

    The "Moderate" menu on project pages, profiles, feed cards, log entries, community threads and replies.
    Moderators only, never on their own things (except pinning their own thread). The /mod/ views check
    everything again."""
    viewer, user = context.get("viewer"), context.get("user")
    if viewer is None or not viewer.can_moderate:
        return {"links": []}
    links = []
    if thread is not None:
        links.append((reverse("moderation:act_thread", args=[thread.pk]), gettext("Moderate this thread")))
    if reply is not None and reply.author_id != user.pk:
        links.append((reverse("moderation:act_reply", args=[reply.pk]), gettext("Moderate this reply")))
    if entry is not None:
        links.append((reverse("moderation:act_log_entry", args=[entry.pk]), gettext("Moderate this update")))
    if project is not None and project.owner_id != user.pk:
        links.append((reverse("moderation:act_project", args=[project.pk]), gettext("Moderate this project")))
    owner = person or (project.owner if project is not None else None)
    if owner is not None and owner.pk != user.pk:
        links.append((reverse("moderation:act_user", args=[owner.username]),
                      gettext("Moderate the profile @%(username)s") % {"username": owner.username}))
    if entry is not None and project is not None and project.owner_id == user.pk:
        links = []
    return {"links": links}


# ---------- Relative dates ----------

# «3 дні тому»: відносний час однією одиницею.
@register.filter
def ago(value):
    """«3 дні тому»: відносний час однією одиницею.

     "3 days ago", "just now": one unit only, localized. For <time> elements with the exact date nearby."""
    if not value:
        return ""
    now = timezone.now()
    if (now - value).total_seconds() < 60:  # also covers small clock differences into the future
        return gettext("just now")
    return gettext("%(time)s ago") % {"time": timesince(value, now, depth=1)}


# ---------- Avatar ----------

# Дві перші літери імені для аватарки без картинки.
def initials(name):
    """Дві перші літери імені для аватарки без картинки."""
    parts = [p for p in re.split(r"[\s_.-]+", str(name)) if p]
    letters = "".join(p[0] for p in parts[:2]) or "?"
    return letters.upper()


# Кругла аватарка або ініціали.
@register.simple_tag
def avatar(name, size=32, src=""):
    """Кругла аватарка або ініціали.

    A round avatar. Without `src` it shows initials.

    `src` must be a local URL: remote images would send visitors' IPs to another site.
    """
    size = int(size)
    if src:
        return format_html(
            '<img class="avatar avatar--{0}" src="{1}" alt="{2}" width="{0}" height="{0}" loading="lazy">',
            size, src, name,
        )
    return format_html(
        '<span class="avatar avatar--{0} avatar--initials" role="img" aria-label="{1}">{2}</span>',
        size, name, initials(name),
    )


# Аватарка людини або її ініціали.
@register.simple_tag
def user_avatar(user, size=32, name=""):
    """Аватарка людини або її ініціали.

    A person's avatar: their stored picture (a file on our disk), else initials of their name.
    `name` is only for pages that have no User object (the styleguide)."""
    label = name or (user.display_name or user.username if user is not None and not isinstance(user, dict) else "")
    picture = getattr(user, "avatar", None)
    if picture:
        try:
            return avatar(label, size, picture.url)
        except ValueError:  # the file field has no file
            pass
    return avatar(label, size)


# Текст журналу збірки як безпечний HTML.
@register.filter
def log_html(text):
    """Текст журналу збірки як безпечний HTML.

    Build-log text as sanitized inline HTML (bold, italic, links, code): the same renderer as the project page."""
    from projects.rendering import render_log_markdown

    return mark_safe(render_log_markdown(text))  # nh3-cleaned inside render_log_markdown


# Іконка для типу посилання профілю.
@register.filter
def link_icon(kind):
    """Іконка для типу посилання профілю.

    Icon name for a profile link kind."""
    from accounts.links import ICONS

    return ICONS.get(kind, "link")


# Коротка адреса посилання для показу.
@register.filter
def link_text(url):
    """Коротка адреса посилання для показу."""
    from accounts.links import display_url

    return display_url(url)


# Назва статусу людини ("Open to work") або "".
@register.filter
def status_label(value):
    """Назва статусу людини ("Open to work") або ""."""
    from accounts.models import User

    return User.Status(value).label if value in User.Status.values else ""


# ---------- Hallmark ----------

# Display names. The internal id "authored" stays; the mark proves repository ownership
# (or 10+ commits), never who wrote the code, so it is shown as "Repo owner".
HALLMARK_LABELS = {
    "authored": _("Repo owner"),
    "live": _("Domain verified"),
    "steady": _("Steady"),
}

# Sizes of the {% hallmark %} chip (s: lists, m: default, l: project page with a fact).
# The cartouche geometry below is still used by the SVG badges (projects/badges.py).
HALLMARK_HEIGHTS = {"s": 16, "m": 24, "l": 40}
GLYPH_STROKE = {"s": 1.5, "m": 1.5, "l": 2}


# Число для SVG-шляху без зайвих нулів.
def _n(value):
    """Число для SVG-шляху без зайвих нулів."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


# Точка на відстані dist від (x, y) у бік (tx, ty).
def _toward(x, y, tx, ty, dist):
    """Точка на відстані dist від (x, y) у бік (tx, ty)."""
    length = math.hypot(tx - x, ty - y)
    return x + (tx - x) * dist / length, y + (ty - y) * dist / length


# Контур марки з підрізаними кутами.
def _cartouche(w, h, cut, soft, inset=0.0):
    """Контур марки з підрізаними кутами.

    Rectangle with cut corners; every joint softened by a short curve."""
    a, b = inset, inset
    w, h = w - 2 * inset, h - 2 * inset
    pts = [(cut, 0), (w - cut, 0), (w, cut), (w, h - cut), (w - cut, h), (cut, h), (0, h - cut), (0, cut)]
    pts = [(x + a, y + b) for x, y in pts]
    out = []
    for i, (x, y) in enumerate(pts):
        start = _toward(x, y, *pts[i - 1], soft)
        end = _toward(x, y, *pts[(i + 1) % len(pts)], soft)
        out.append(f"{'L' if out else 'M'}{_n(start[0])} {_n(start[1])}Q{_n(x)} {_n(y)} {_n(end[0])} {_n(end[1])}")
    return "".join(out) + "Z"


# Коло як SVG-шлях.
def _circle(cx, cy, r):
    """Коло як SVG-шлях."""
    return f"M{_n(cx - r)} {_n(cy)}a{_n(r)} {_n(r)} 0 1 0 {_n(2 * r)} 0a{_n(r)} {_n(r)} 0 1 0 {_n(-2 * r)} 0Z"


# Прямокутник як SVG-шлях.
def _rect(x0, y0, x1, y1):
    """Прямокутник як SVG-шлях."""
    return f"M{_n(x0)} {_n(y0)}H{_n(x1)}V{_n(y1)}H{_n(x0)}Z"


# Знак марки як заливка для вирізання.
def _glyph(kind, cx, cy, g, sw):
    """Знак марки як заливка для вирізання.

    Glyph as filled outlines, so it can be cut out of the ink with fill-rule evenodd."""
    u, hs = g / 12, sw / 2
    if kind == "authored":  # commit node: a ring on a line
        r = 2.5 * u
        return (
            _circle(cx, cy, r + hs) + _circle(cx, cy, r - hs)
            + _rect(cx - 6 * u, cy - hs, cx - r - hs, cy + hs)
            + _rect(cx + r + hs, cy - hs, cx + 6 * u, cy + hs)
        )
    if kind == "live":  # a dot inside a ring
        r = 4.25 * u
        return _circle(cx, cy, r + hs) + _circle(cx, cy, r - hs) + _circle(cx, cy, 1.6 * u)
    # steady: three equal bars
    return "".join(_rect(cx + dx - hs, cy - 4 * u, cx + dx + hs, cy + 4 * u) for dx in (-3.5 * u, 0, 3.5 * u))


# Геометрія марки заданого розміру.
@lru_cache(maxsize=16)
def hallmark_geometry(kind, size):
    """Геометрія марки заданого розміру."""
    h = HALLMARK_HEIGHTS[size]
    w = h * 5 / 4
    cut = h / 5
    soft = min(2.0, cut * 0.3)
    shape = _cartouche(w, h, cut, soft)
    glyph = _glyph(kind, w / 2, h / 2, h * 0.6, GLYPH_STROKE[size])
    return {
        "w": _n(w),
        "vh": _n(h + 1),
        "solid": shape + glyph,
        "glyph": glyph,
        "outline": _cartouche(w, h, cut - 0.2, soft, inset=0.5),
        # Deboss: shadow along the inner top edge, light along the outer bottom edge.
        "shade": f"M0.6 {_n(cut + 0.4)}L{_n(cut + 0.4)} 0.6H{_n(w - cut - 0.4)}L{_n(w - 0.6)} {_n(cut + 0.4)}",
        "lip": f"M0.2 {_n(h - cut + 0.7)}L{_n(cut - 0.2)} {_n(h + 0.5)}H{_n(w - cut + 0.2)}L{_n(w - 0.2)} {_n(h - cut + 0.7)}",
    }


# Марка (зароблена чи «ще ні») з фактом.
@register.inclusion_tag("includes/hallmark.html")
def hallmark(kind, size="m", earned=True, fact=""):
    """Марка (зароблена чи «ще ні») з фактом.

    {% hallmark "authored" size="l" earned=True fact="Owner of org/repo" %}"""
    if kind not in HALLMARK_LABELS or size not in HALLMARK_HEIGHTS:
        raise ValueError(f"Unknown hallmark {kind!r} or size {size!r}")
    return {
        "kind": kind,
        "size": size,
        "earned": bool(earned),
        "label": HALLMARK_LABELS[kind],
        "fact": fact,
    }


STAMP_VARIANTS = ("compact", "full")


# Знак марки для штампа (контур для fill-rule evenodd у полі 24×24).
@lru_cache(maxsize=8)
def stamp_glyph(kind):
    """Знак марки для штампа (контур для fill-rule evenodd у полі 24×24).

    The hallmark's own glyph (commit node, ring with a dot, three bars), the same shapes as the SVG badges."""
    return _glyph(kind, 12, 12, 18, 1.75)


# Штамп hallmark: compact, full (з датами) або «ще ні».
@register.inclusion_tag("includes/hallmark_stamp.html")
def hallmark_stamp(kind, variant="compact", earned=True, earned_at=None, confirmed_at=None):
    """Штамп hallmark: compact, full (з датами) або «ще ні».

    {% hallmark_stamp "live" "full" True hallmark.earned_at row.last_confirmed_at %}: the brand's stamp for a hallmark
    (styles: components.css "Штамп hallmark"). Dates are passed in by the page (they come from proof.py and the
    verification rows); a missing date simply leaves its line out. Not earned: dashed, "Not yet", never a date.
    The small {% hallmark %} chip stays for dense places that already use it."""
    if kind not in HALLMARK_LABELS or variant not in STAMP_VARIANTS:
        raise ValueError(f"Unknown hallmark {kind!r} or stamp variant {variant!r}")
    earned = bool(earned)
    return {
        "kind": kind,
        "variant": variant,
        "earned": earned,
        "label": HALLMARK_LABELS[kind],
        "glyph": stamp_glyph(kind),
        "earned_at": earned_at if earned else None,
        "confirmed_at": confirmed_at if earned else None,
    }


# Назва марки без самої марки.
@register.simple_tag
def hallmark_label(kind):
    """Назва марки без самої марки.

    {% hallmark_label "live" %}: the display name of a hallmark, without the chip."""
    return HALLMARK_LABELS[kind]


# ---------- Site header and footer ----------

# Адреса маршруту або "", якщо його немає.
def _url(name, *args):
    """Адреса маршруту або "", якщо його немає.

    URL for a named route, or "" if the page does not exist yet."""
    try:
        return reverse(name, args=args)
    except NoReverseMatch:
        return ""


# Повна адреса на SITE_URL для Open Graph.
@register.simple_tag
def absolute_url(url):
    """Повна адреса на SITE_URL для Open Graph.

    {% absolute_url cover.image.url %}: full URL on SITE_URL for Open Graph. Already absolute URLs (a CDN) stay."""
    return site_absolute_url(url)


# Повна адреса картинки для Open Graph або "".
@register.simple_tag
def og_media_url(file_field):
    """Повна адреса картинки для Open Graph або "".

    {% og_media_url person.avatar as image %}: the picture's absolute URL, or "" when it is missing or the storage
    gives a signed, expiring URL (a query string, as private S3 does): a link preview cached for longer than the
    signature would show a broken image, so the page falls back to the default image instead."""
    if not file_field:
        return ""
    url = file_field.url
    if "?" in url:
        return ""
    return site_absolute_url(url)


# JSON-LD Organization і WebSite для головної.
@register.simple_tag
def home_ld():
    """JSON-LD Organization і WebSite для головної."""
    from pages import seo
    return mark_safe('<script type="application/ld+json">' + seo.json_ld(seo.home_graph()) + "</script>")


# JSON-LD BreadcrumbList: {% breadcrumbs_ld "Home" "/" "Name" url ... %} (назва, шлях, назва, шлях).
@register.simple_tag
def breadcrumbs_ld(*pairs):
    """JSON-LD BreadcrumbList: {% breadcrumbs_ld "Home" "/" "Name" url ... %} (назва, шлях, назва, шлях)."""
    from pages import seo
    crumbs = list(zip(pairs[0::2], pairs[1::2]))
    return mark_safe('<script type="application/ld+json">' + seo.json_ld(seo.breadcrumb_ld(crumbs)) + "</script>")


# Канонічна адреса поточної сторінки.
@register.simple_tag(takes_context=True)
def canonical_url(context):
    """Канонічна адреса поточної сторінки.

    {% canonical_url %}: this page on SITE_URL, without the query string (og:url, rel=canonical)."""
    request = context.get("request")
    from config.languages import DOCUMENT_PATHS

    path = request.path if request else "/"
    if request and path in DOCUMENT_PATHS and request.GET.get("lang") in dict(settings.LANGUAGES):
        return site_absolute_url(f"{path}?lang={request.LANGUAGE_CODE}")
    return site_absolute_url(path)


# Статична адреса, що змінюється разом з файлом.
@register.simple_tag
def static_v(path):
    """Статична адреса, що змінюється разом з файлом.

    {% static_v brand.FAVICON_ICO %}: a static URL that changes when the file changes.

    In production the name is already hashed (favicon.3f2a1c.svg). Without the manifest storage (development,
    tests) "?v=<content hash>" is added, so browsers that keep icons in their own cache fetch the new file.
    """
    url = static(path)
    if isinstance(staticfiles_storage, ManifestFilesMixin):
        return url
    full_path = finders.find(path)
    if not full_path:
        return url
    with open(full_path, "rb") as fh:
        version = hashlib.sha256(fh.read()).hexdigest()[:10]
    return f"{url}?v={version}"


# Адреса маршруту або "".
@register.simple_tag
def maybe_url(name, *args):
    """Адреса маршруту або "".

    {% maybe_url "pages:legal" "terms" as terms_url %}: the URL, or "" if the page does not exist yet."""
    return _url(name, *args)


# Links appear by themselves once these URL names exist.
NAV_LINKS = [("social:feed", (), _("For You")), ("pages:explore", (), _("Discover")), ("news:list", (), _("News")),
             ("community:home", (), _("Community"))]  # the last one only while community.flags.enabled()
# Footer columns: (heading, [(url name, args, label)]). A link appears only once its URL exists; Community only while
# community.flags.enabled() says it is on (like the header).
FOOTER_COLUMNS = [
    (_("Product"), [("social:feed", (), _("For You")), ("pages:explore", (), _("Discover")), ("news:list", (), _("News")),
                    ("community:home", (), _("Community")), ("billing:pricing", (), _("Pricing"))]),
    (_("Company"), [("pages:about", (), _("About")), ("pages:how_proof_works", (), _("How proof works")),
                    ("support:form", (), _("Support"))]),
    (_("Legal"), [("pages:legal", ("privacy",), _("Privacy")), ("pages:legal", ("terms",), _("Terms")),
                  ("pages:legal", ("cookies",), _("Cookies"))]),
]

DEMO_USER = {"name": "Olena Marchenko", "username": "olena"}


# Хедер сайту (також демо для styleguide).
@register.inclusion_tag("includes/site_header.html", takes_context=True)
def site_header(context, demo="", compact=False):
    """Хедер сайту (також демо для styleguide).

    Header. `demo` ("signed-in" or "signed-out") fills every slot with sample links for the styleguide."""
    request = context.get("request")
    path = request.path if request else ""
    # Nested pages keep their section lit: /news/<slug>/ lights News, /community/t/... lights Community.
    # The styleguide's demo headers show every link and ask nothing of the database.
    community_on = True if demo else community_flags.enabled()
    links = []
    for name, args, label in NAV_LINKS:
        if name.startswith("community:") and not community_on:
            continue
        url = "#" if demo else _url(name, *args)
        if url:
            links.append({"url": url, "label": label, "current": url != "#" and path.startswith(url)})
    if demo and links:
        links[0]["current"] = True

    user = context.get("user")
    if demo:
        signed_in = demo == "signed-in"
        me = DEMO_USER if signed_in else None
        profile_url = new_url = login_url = settings_url = logout_url = "#"
    else:
        signed_in = bool(user and user.is_authenticated)
        me = {"name": user.display_name or user.username, "username": user.username, "user": user} if signed_in else None
        profile_url = _url("accounts:profile", user.username) if signed_in else ""
        new_url = _url("projects:new")
        login_url = _url("account_login")
        settings_url = _url("accounts:settings")
        logout_url = _url("account_logout")

    viewer = context.get("viewer")
    moderator = bool(not demo and viewer is not None and viewer.can_moderate)
    # Reply notifications (community). The mark comes from the user row, so it costs no query.
    community = bool(not demo and signed_in and community_on)
    from .. import stats  # here: the stats module reads accounts models

    if demo:
        user_stat = {"value": 128, "text": "128", "before": "", "after": " verified projects",
                     "exact": "128 verified projects", "animate": False}
    else:
        user_stat = stats.header_stat()
    return {
        **_prefs_context(context, demo),
        "user_stat": user_stat,
        "notifications_url": reverse("community:notifications") if community else "",
        "has_new_replies": bool(community and user.community_notified_at),
        "mod_url": reverse("moderation:queue") if moderator else "",
        "mod_count": viewer.open_reports if moderator else 0,
        "brand": context.get("brand"),
        "home_url": reverse("pages:landing"),
        "links": links,
        "signed_in": signed_in,
        "me": me,
        "profile_url": profile_url,
        "new_url": new_url,
        "login_url": login_url,
        "settings_url": settings_url,
        "logout_url": logout_url,
        "has_menu": bool(links or signed_in or login_url),
        "compact": compact,
        "demo": bool(demo),
    }


# Дані для перемикачів мови й теми (футер і меню телефону: includes/prefs.html).
def _prefs_context(context, demo=False):
    """Дані для перемикачів мови й теми (футер і меню телефону: includes/prefs.html)."""
    request = context.get("request")
    return {
        "set_language_url": "#" if demo else _url("set_language"),
        "languages": settings.LANGUAGES,
        "current_language": get_language(),
        "next_url": request.get_full_path() if request else "/",
        "csrf_token": context.get("csrf_token"),
    }


# Футер сайту: бренд, колонки посилань, «© рік Shipmark», мова й тема.
@register.inclusion_tag("includes/site_footer.html", takes_context=True)
def site_footer(context, demo=False, flush=False):
    """Футер сайту: бренд, колонки посилань, «© рік Shipmark», мова й тема.

    Footer. `flush`: starts right under a dark band, without margin or hairline (landing). The copyright names only
    the site (brand.SITE_NAME), never a person; who runs the site is said in Privacy and Terms (LEGAL_OPERATOR_NAME)."""
    community_on = True if demo else community_flags.enabled()
    columns = []
    for heading, items in FOOTER_COLUMNS:
        links = []
        for name, args, label in items:
            if name.startswith("community:") and not community_on:
                continue
            if name == "billing:pricing" and not context.get("billing_enabled"):
                continue
            url = "#" if demo else _url(name, *args)
            if url:
                links.append({"url": url, "label": label})
        if links:
            columns.append({"heading": heading, "links": links})
    brand = context.get("brand")
    return {
        **_prefs_context(context, demo),
        "brand": brand,
        "home_url": "#" if demo else reverse("pages:landing"),
        "columns": columns,
        "social_links": getattr(brand, "SOCIAL_LINKS", {}),
        "year": timezone.now().year,
        "demo": demo,
        "flush": flush,
    }
