"""Email previews for self-checks: the HTML of every email kind and screenshots (light and dark mode, 390 and 700 px).

    python scripts/email_previews.py                # -> .upgrade-screens/emails/
    python scripts/email_previews.py --lang uk      # one more language (the default is English)
    python scripts/email_previews.py --no-shots     # only the HTML files

Renders every email with the real templates and emails.outbox.render_email, from made-up sample data (no database:
the person is an unsaved User). Saves <kind>-<lang>.html and <kind>-<lang>.txt, then opens each HTML file with
Playwright (Chromium) at 390 and 700 px wide with prefers-color-scheme light and dark and saves full-page PNGs.
Mail clients differ: this shows the HTML as a modern client draws it; dark mode follows the template's own
@media (prefers-color-scheme: dark) rules, as Apple Mail and Outlook.com do.
"""
import argparse
import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".upgrade-screens" / "emails"
WIDTHS = (390, 700)
SCHEMES = ("light", "dark")


# Set up Django (dev settings, no database).
def setup_django():
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    import django

    django.setup()


# Sample data for every email kind.
def samples():
    from emails.models import EmailOutbox

    Kind = EmailOutbox.Kind
    project = {"project_name": "Relaybox", "project_url": "https://shipmark.org/u/olena-ruta/relaybox/",
               "domain": "relaybox.dev", "steady_percent": 95, "window_days": 30}
    down = datetime(2026, 11, 20, 14, 30, tzinfo=UTC)
    monday = date(2026, 11, 16)
    change = lambda d, p=0: {"dir": d, "pct": p}  # noqa: E731
    summary = [
        {"label": "Profile views", "current": 34, "change": change("up", 13)},
        {"label": "Project views", "current": 58, "change": change("down", 4)},
        {"label": "Visit live clicks", "current": 12, "change": change("new")},
        {"label": "Contact clicks", "current": 0, "change": change("none")},
    ]
    line = lambda name, owner: {"name": name, "owner": owner, "url": f"https://shipmark.org/u/x/{name.lower().replace(' ', '-')}/"}  # noqa: E731
    return {
        Kind.DIGEST: {
            "week_number": 47, "week_start": monday, "week_end": monday + timedelta(days=6), "summary": summary,
            "has_activity": True, "streak": 6, "shipped_this_week": False,
            "earned": [{"kind": "steady", "project": "Relaybox", "url": project["project_url"]}],
            "lost": [{"kind": "live", "project": "Tidy Invoices", "url": "https://shipmark.org/u/olena-ruta/tidy-invoices/"}],
            "followers": 3, "shipped": [line("Quiet Standup", "pixelmoth"), line("Spellbook CLI", "Марко Ліс")],
            "featured": [line("Pocket Atlas", "Олена")],
            "insights_url": "https://shipmark.org/settings/insights/", "new_project_url": "https://shipmark.org/new/",
        },
        Kind.DOMAIN_LOST: {**project, "steady_lost": True},
        Kind.SITE_DOWN: {**project, "down_since": down, "status_code": 503, "failures": 2},
        Kind.SITE_UP: {**project, "down_since": down},
        Kind.STEADY_EARNED: project,
        Kind.STEADY_LOST: project,
        Kind.FOLLOWERS: {
            "followers": [{"name": "Marko Lis", "username": "marko", "url": "https://shipmark.org/u/marko/"},
                          {"name": "pixelmoth", "username": "pixelmoth", "url": "https://shipmark.org/u/pixelmoth/"}],
            "total": 7, "more": 5, "profile_url": "https://shipmark.org/u/olena-ruta/",
        },
        Kind.CONFIRM: {"confirm_url": "https://shipmark.org/email/confirm/eyJ1Ijo0MiwiZSI6Im1lQHdvcmsuZXhhbXBsZSJ9:1tSample/"},
    }


# Render every email and save its HTML and text; return the list of HTML files.
def render_all(languages):
    from accounts.models import User
    from emails.outbox import render_email

    OUT.mkdir(parents=True, exist_ok=True)
    files = []
    for language in languages:
        user = User(pk=42, username="olena-ruta", email="olena@example.com", preferred_language=language)
        for kind, context in samples().items():
            subject, text, html, headers = render_email(user, kind, context, language)
            stem = f"{kind}-{language}"
            (OUT / f"{stem}.html").write_text(html)
            (OUT / f"{stem}.txt").write_text(f"Subject: {subject}\n" + "".join(f"{k}: {v}\n" for k, v in headers.items()) + "\n" + text)
            files.append(OUT / f"{stem}.html")
    return files


# Shoot every HTML file at two widths and in two colour schemes.
def screenshot(files):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chromium")  # the full Chromium that screens.py installs
        for scheme in SCHEMES:
            for width in WIDTHS:
                page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
                for path in files:
                    page.goto(path.as_uri())
                    page.screenshot(path=str(path.with_name(f"{path.stem}-{width}-{scheme}.png")), full_page=True)
                page.close()
        browser.close()


# Entry point: arguments, rendering, screenshots.
def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lang", action="append", default=[], help="Extra language (repeatable), e.g. uk")
    parser.add_argument("--no-shots", action="store_true", help="Only write the HTML and text files.")
    args = parser.parse_args()
    setup_django()
    files = render_all(["en", *args.lang])
    if not args.no_shots:
        screenshot(files)
    print(f"Saved {len(files)} emails to {OUT}" + ("" if args.no_shots else f" with {len(files) * 4} screenshots"))


if __name__ == "__main__":
    main()
