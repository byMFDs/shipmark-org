"""Довгі сторінки з markdown: content/<lang>/<slug>.md з запасним англійським.

Long pages written as markdown: content/<lang>/<slug>.md, falling back to content/en/.

Editing the .md file changes the page; no code or restart needed.
Placeholders like {{ contact_email }} are filled by plain text replacement (_placeholders, docs/EDITING.md).
"""
import re
from html import unescape

import markdown
import nh3
from django.conf import settings
from django.utils.translation import get_language

from config import branding

SLUG_RE = re.compile(r"^[a-z0-9-]+$")

ALLOWED_TAGS = {
    "p", "br", "hr", "h1", "h2", "h3", "h4", "strong", "em", "code", "pre", "blockquote",
    "ul", "ol", "li", "a", "table", "thead", "tbody", "tr", "th", "td",
}
# Heading ids come from "## Title {#anchor}" (attr_list), so pages can link to a section.
ALLOWED_ATTRIBUTES = {"a": {"href", "title"}, "h2": {"id"}, "h3": {"id"}}
ALLOWED_SCHEMES = {"http", "https", "mailto"}
H1_RE = re.compile(r"^#\s+(.+?)\s*#*\s*$", re.MULTILINE)


def _placeholders():
    """Значення підстановок для markdown-сторінок.

    {{ site_name }} and {{ contact_email }} come from config/branding.py; {{ legal_operator_name }} and
    {{ legal_contact_email }} (Privacy and Terms: who runs the site and where legal requests go) from the environment,
    LEGAL_OPERATOR_NAME (default "Shipmark") and LEGAL_CONTACT_EMAIL (default CONTACT_EMAIL); {{ terms_version }} from
    settings. docs/EDITING.md lists them."""
    return {
        "{{ site_name }}": branding.SITE_NAME,
        "{{ contact_email }}": branding.CONTACT_EMAIL,
        "{{ legal_operator_name }}": settings.LEGAL_OPERATOR_NAME or branding.SITE_NAME,
        "{{ legal_contact_email }}": settings.LEGAL_CONTACT_EMAIL or branding.CONTACT_EMAIL,
        "{{ terms_version }}": settings.TERMS_VERSION,
    }


def fill_placeholders(text):
    """Підставляє значення простою заміною тексту.

    Plain text replacement (not the template engine), so a .md file can never run template code."""
    for key, value in _placeholders().items():
        text = text.replace(key, str(value))
    return text


def render_markdown(text):
    """Markdown у безпечний HTML.

    Markdown to safe HTML. Raw HTML in the source is stripped by the allowlist."""
    html = markdown.markdown(text, extensions=["tables", "fenced_code", "attr_list"])
    return nh3.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=ALLOWED_SCHEMES,
        link_rel="noopener",
    )


def description_from(html):
    """Перший абзац сторінки як короткий опис для meta description (до 160 символів).

    The first paragraph of the page as plain text, cut at a word boundary."""
    match = re.search(r"<p>(.*?)</p>", html, re.S)
    if not match:
        return ""
    text = " ".join(re.sub(r"<[^>]+>", "", match.group(1)).split())
    text = unescape(text)
    if len(text) <= 160:
        return text
    return text[:157].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


def load_page(slug, language=None):
    """Заголовок і HTML сторінки або None.

    Return {"title", "html", "language"} for a page, or None if no file exists.

    `language` is the language of the file actually used (en when we fell back).
    """
    if not SLUG_RE.match(slug):
        return None
    language = language or get_language() or settings.LANGUAGE_CODE
    # "pt-br" looks in content/pt-br/, then content/pt/, then content/en/.
    for lang in dict.fromkeys([language.lower(), language.split("-")[0].lower(), settings.LANGUAGE_CODE]):
        path = settings.CONTENT_DIR / lang / f"{slug}.md"
        if path.is_file():
            text = fill_placeholders(path.read_text(encoding="utf-8"))
            match = H1_RE.search(text)
            html = render_markdown(text)
            return {"title": match.group(1) if match else "", "html": html, "language": lang,
                    "description": description_from(html)}
    return None


SECTION_RE = re.compile(r'<h2 id="([a-z0-9-]+)">(.*?)</h2>', re.S)


def split_sections(html):
    """Ділить HTML сторінки на вступ і розділи за заголовками h2 з якорями.

    (intro_html, [{"id", "title", "html"}]) for a page whose sections start with "## Title {#anchor}". The intro is
    everything before the first such heading (the h1 and the lede). Titles are plain text (tags removed), for the
    table of contents; the heading itself is rendered by the template with the same id, so links like
    /how-proof-works/#live keep working. The HTML was already sanitized by render_markdown."""
    parts = SECTION_RE.split(html)
    intro, rest = parts[0], parts[1:]
    sections = []
    for anchor, title, body in zip(rest[0::3], rest[1::3], rest[2::3]):
        sections.append({"id": anchor, "title": unescape(re.sub(r"<[^>]+>", "", title)).strip(), "title_html": title,
                         "html": body})
    return intro, sections
