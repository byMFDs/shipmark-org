"""Follow every internal link of the local screenshot site and report broken or unfinished pages.

Uses the same separate SQLite database and sign-in sessions as scripts/screens.py (it prepares them if needed), so
the developer's own database is never touched. For each role (guest, member, administrator) and each language it
opens pages through Django's test client, follows links on this site and checks:
  - the status is below 400;
  - HTML pages have a non-empty <title> and every <img> has an alt attribute;
  - guest pages declare the requested <html lang> (signed-in people see their saved language);
  - public pages have a meta description;
  - no placeholder text (TODO, lorem ipsum, "Woo-hoo") is shown.
Usage: python scripts/crawl.py [--languages en,uk] [--roles anon,builder,admin] [--limit 700]
Exit code 1 when anything is wrong; the report goes to .upgrade-screens/crawl-report.txt.
"""
import argparse
import os
import re
import sys
from collections import deque
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import screens  # noqa: E402  (shares the database, the environment and the sessions)

# "TODO" only in capitals: "Todo" is a normal word in Spanish and Portuguese.
PLACEHOLDERS = re.compile(r"\bTODO\b|(?i:lorem ipsum|Woo-?hoo|Hooo-?hooo)")
# Paths that change data or end the session on GET, or are not pages.
SKIP = ("/logout/", "/i/view/", "/static/", "/media/", "/billing/webhook/", "/email/webhooks/", "/_dev/")


# Collect links, images, the title, the description and the page language from one HTML page.
class PageParser(HTMLParser):
    # Start with nothing found.
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.images_without_alt, self.title, self.in_title = [], 0, "", False
        self.description, self.lang = None, None
        self.text = []

    # Note links, images, the language and the description.
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
        elif tag == "img" and "alt" not in attrs:
            self.images_without_alt += 1
        elif tag == "html":
            self.lang = attrs.get("lang")
        elif tag == "meta" and attrs.get("name") == "description":
            self.description = attrs.get("content", "")
        elif tag == "title":
            self.in_title = True

    # Leave the title when it closes.
    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    # Keep the title text and the visible text.
    def handle_data(self, data):
        if self.in_title:
            self.title += data
        self.text.append(data)


# Turn a link on a page into a path on this site, or None when it leads elsewhere or must be skipped.
def internal(base, href, admin_prefix):
    href = urldefrag(urljoin(base, href)).url
    parts = urlsplit(href)
    if parts.scheme not in ("", "http") or parts.netloc not in ("", "localhost:8000", "testserver"):
        return None
    path = parts.path + (f"?{parts.query}" if parts.query else "")
    if any(path.startswith(prefix) or prefix in path for prefix in SKIP):
        return None
    if path.startswith(admin_prefix) and ("?" in path or "/delete/" in path or "/history/" in path):
        return None  # admin sorting, filters and delete pages repeat the same templates
    return path


# Crawl the site as one role in one language; return the number of pages and the list of problems.
def crawl(client, role, language, limit, admin_prefix):
    seen, problems = set(), []
    queue = deque(["/"] + ([admin_prefix] if role == "admin" else []) + (["/settings/"] if role != "anon" else []))
    while queue and len(seen) < limit:
        path = queue.popleft()
        if path in seen:
            continue
        seen.add(path)
        response = client.get(path, HTTP_ACCEPT_LANGUAGE=language)
        if response.status_code in (301, 302, 303, 307, 308):
            target = internal(path, response["Location"], admin_prefix)
            if target and target not in seen:
                queue.append(target)
            continue
        if response.status_code >= 400:
            problems.append(f"{response.status_code} {path}")
            continue
        if "text/html" not in response.get("Content-Type", ""):
            continue
        page = PageParser()
        page.feed(response.content.decode("utf-8", "replace"))
        is_admin = path.startswith(admin_prefix)
        if not page.title.strip():
            problems.append(f"empty <title> {path}")
        if page.images_without_alt:
            problems.append(f"{page.images_without_alt} <img> without alt {path}")
        if not is_admin and role == "anon" and (page.lang or "").lower() != language.lower():
            problems.append(f"lang={page.lang} instead of {language} {path}")
        if not is_admin and role == "anon" and not (page.description or "").strip():
            problems.append(f"no meta description {path}")
        match = PLACEHOLDERS.search(" ".join(page.text))
        if match:
            problems.append(f"placeholder text '{match.group()}' {path}")
        for href in page.links:
            target = internal(path, href, admin_prefix)
            if target and target not in seen:
                queue.append(target)
    return len(seen), problems


# Prepare the database and sessions, then crawl every requested role and language.
def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--languages", help="Comma-separated language codes (default: every language)")
    parser.add_argument("--roles", default="anon,builder,admin", help="anon, builder, newcomer, admin")
    parser.add_argument("--limit", type=int, default=700, help="Pages per role and language")
    args = parser.parse_args()
    state = screens.prepare_database()
    os.environ.update(screens.django_env())
    import django
    django.setup()
    from django.conf import settings
    from django.test import Client

    languages = args.languages.split(",") if args.languages else [code for code, _name in settings.LANGUAGES]
    admin_prefix = "/" + settings.ADMIN_URL
    report, total_pages, total_problems = [], 0, 0
    for role in args.roles.split(","):
        # A signed-in person always sees their saved language, so their pages are crawled once.
        for language in (languages if role == "anon" else languages[:1]):
            client = Client(HTTP_HOST="localhost:8000")
            client.cookies[settings.LANGUAGE_COOKIE_NAME] = language
            if role != "anon":
                client.cookies[settings.SESSION_COOKIE_NAME] = state[f"{role}_session"]
            pages, problems = crawl(client, role, language, args.limit, admin_prefix)
            total_pages += pages
            total_problems += len(problems)
            report.append(f"{role} {language}: {pages} pages, {len(problems)} problems")
            report.extend(f"  {line}" for line in problems)
            print(report[-1 - len(problems)])
    out = screens.OUT_ROOT / "crawl-report.txt"
    out.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"{total_pages} pages crawled, {total_problems} problems. Report: {out.relative_to(ROOT)}")
    return 1 if total_problems else 0


if __name__ == "__main__":
    sys.exit(main())
