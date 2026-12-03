"""Site screenshots with one command for self-checks (local only, a separate SQLite).

Screenshots of the main pages at several widths, in the light and the dark theme.

    python scripts/screens.py before              # -> .upgrade-screens/before/
    python scripts/screens.py after-part-3        # -> .upgrade-screens/after-part-3/
    python scripts/screens.py check --only landing,project --widths 360,1440 --themes dark
    python scripts/screens.py before --reseed     # rebuild the screenshot database first
    python scripts/screens.py --clean             # delete the screenshot database and the files it created
    python scripts/screens.py check --only landing --widths 360x640,390x844 --fold   # + first-screen shots
    python scripts/screens.py empty-site --empty --only landing,discover            # a new site with no data

What it does:
1. Uses its own database, .upgrade-screens/screens.sqlite3 (never db.sqlite3), with config.settings.dev.
   On the first run it migrates it, adds people and community threads with the project's own tool
   (`manage.py community_testdata seed`), then a few projects with proof facts, a news post and an admin
   account (the project has no generator for those). Everything is made up and stays on this machine.
2. Starts `runserver` in the background on localhost (default port 8765) and always stops it at the end.
3. Opens every page (PAGES below: the 12 of part 1 plus the phone menu, the owner's project view, support, community,
   sign-in, the error templates, the styleguide and admin lists) with Playwright (Chromium) at 360,
   390, 768, 1024, 1280 and 1440 px, light and dark,
   with reduced motion (final states, no half-played animations), and saves full-page PNGs.
4. Writes report.txt next to the images: HTTP status, console errors, horizontal page scroll and the page height per
   shot (a known message from the admin's vendor jQuery is listed as "vendor", not as a problem).
--audit: also checks every site page (not the admin) for text or controls that touch the screen edge (less than 16px from it under 360px
wide, 20px from 360px) and, up to 1024px wide, for tap targets under 44px (the browser then reports a touch screen).
Problems are listed in report.txt. --no-png skips saving the pictures (faster audits).
Sizes: a width uses the usual height for it (HEIGHTS); "390x844" sets both. --fold also saves the first screen only
(<page>-<size>-<theme>-fold.png), to check what a phone shows before any scrolling.
--empty: a separate, freshly migrated database with no people and no projects (.upgrade-screens/empty.sqlite3), for
pages that must look right on a brand-new site (pages that need the fixtures are skipped).
--billing-off / --email-off: skip the screens that are disabled by those independent flags.
Tip: PUBLIC_VERIFIED_COUNT_MIN=1 python scripts/screens.py ... shows the header's verified count (the fixtures have 4).

Needs the dev requirements (playwright) and `python -m playwright install chromium`.
Uploaded files (avatars, screenshots) go to the usual media/ folder; --clean removes the ones this database made.
"""
import argparse
import io
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_ROOT = ROOT / ".upgrade-screens"
DB_PATH = OUT_ROOT / "screens.sqlite3"
EMPTY_DB_PATH = OUT_ROOT / "empty.sqlite3"
STATE_PATH = OUT_ROOT / "screens-state.json"
DATASET = "screens"
WIDTHS = (360, 390, 768, 1024, 1280, 1440)
HEIGHTS = {360: 780, 390: 844, 768: 1024, 1024: 768, 1280: 800, 1440: 900}
THEMES = ("light", "dark")
AUDIT = False    # set by --audit
NO_PNG = False   # set by --no-png

# Layout audit run inside the page: text and controls near the screen edges, and small tap targets.
AUDIT_JS = """() => {
  const vw = document.documentElement.clientWidth;
  const minPad = (vw >= 360 ? 20 : 16) - 1;
  const edge = [], tap = [];
  const name = (el) => {
    const cls = typeof el.className === "string" ? el.className.trim().split(/\\s+/).slice(0, 2).join(".") : "";
    return el.tagName.toLowerCase() + (cls ? "." + cls : "");
  };
  const scroller = (el) => {
    for (let n = el.parentElement; n && n !== document.body; n = n.parentElement) {
      const o = getComputedStyle(n).overflowX;
      if ((o === "auto" || o === "scroll") && n.scrollWidth > n.clientWidth) return true;
    }
    return false;
  };
  // Not shown to a person: hidden, transparent, clipped to a pixel, or parked off screen on purpose (a honeypot field).
  const hidden = (el) => {
    const st = getComputedStyle(el);
    if (st.visibility === "hidden" || st.display === "none" || st.opacity === "0") return true;
    if (el.closest("[hidden], .visually-hidden, .badge-symbols")) return true;
    const r = el.getBoundingClientRect();
    return r.width <= 1 || r.height <= 1 || r.right < 0 || r.left > document.documentElement.clientWidth;
  };
  // Text that sits too close to a screen edge.
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!node.nodeValue.trim()) continue;
    const el = node.parentElement;
    if (!el || ["SCRIPT", "STYLE", "NOSCRIPT"].includes(el.tagName) || hidden(el) || scroller(el)) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    const r = range.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    if (r.left < minPad || r.right > vw - minPad) edge.push(name(el) + " «" + node.nodeValue.trim().slice(0, 24) + "» " + Math.round(r.left) + ".." + Math.round(r.right));
  }
  // Images, buttons and fields too.
  for (const el of document.querySelectorAll("img, button, input:not([type=hidden]), select, textarea, .btn")) {
    if (hidden(el) || scroller(el)) continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    if (r.left < minPad || r.right > vw - minPad) edge.push(name(el) + " " + Math.round(r.left) + ".." + Math.round(r.right));
  }
  // Tap targets up to 1024px: a text link needs 44px of height, an icon button 44px both ways.
  if (vw <= 1024) {
    const targets = "button, .btn, summary, select, input:not([type=hidden]):not([type=checkbox]):not([type=radio]), .tabs__link, .site-nav__link, .lang-menu__item, .site-footer__links a, .user-menu__item, .user-links a";
    for (const el of document.querySelectorAll(targets)) {
      if (hidden(el) || el.closest(".user-mark")) continue;
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) continue;
      const icon = el.classList.contains("btn--icon");
      if (r.height < 43.5 || (icon && r.width < 43.5)) tap.push(name(el) + " " + Math.round(r.width) + "x" + Math.round(r.height));
    }
  }
  const unique = (list) => [...new Set(list)];
  return { edge: unique(edge), tap: unique(tap) };
}"""
# Page id -> (who looks at it, how the address is built from the state file).
PAGES = {
    "landing": ("anon", lambda s: "/"),
    "foryou": ("builder", lambda s: "/feed/"),
    "discover": ("anon", lambda s: "/explore/"),
    "discover-people": ("anon", lambda s: f"/explore/?tab=people&q={s['people_query']}"),
    "project": ("anon", lambda s: s["project_url"]),
    # Project and directory states for part 5.
    "project-sparse": ("anon", lambda s: s["sparse_project_url"]),
    "project-collecting": ("anon", lambda s: s["collecting_project_url"]),
    "project-edit": ("builder", lambda s: s["project_url"] + "edit/"),
    "discover-featured": ("anon", lambda s: "/explore/?tag=devtools&hallmark=authored&sort=proven"),
    "foryou-empty": ("anon", lambda s: "/feed/"),
    "profile": ("anon", lambda s: s["profile_url"]),
    "settings": ("builder", lambda s: "/settings/"),
    # Profiles, tabs and directory states for part 4.
    "profile-owner": ("builder", lambda s: s["profile_url"]),
    "profile-empty": ("anon", lambda s: f"/u/{s['newcomer']}/"),
    "profile-empty-owner": ("newcomer", lambda s: f"/u/{s['newcomer']}/"),
    "profile-proof": ("anon", lambda s: s["profile_url"] + "?tab=proof"),
    "profile-log": ("anon", lambda s: s["profile_url"] + "?tab=log"),
    "builders": ("anon", lambda s: "/builders/"),
    "builders-filtered": ("builder", lambda s: "/builders/?hire=1&verified=1"),
    "settings-hiring": ("builder", lambda s: "/settings/?section=hiring"),
    "settings-skills": ("builder", lambda s: "/settings/?section=skills"),
    "settings-pinned": ("builder", lambda s: "/settings/?section=pinned"),
    "settings-share": ("builder", lambda s: "/settings/?section=share"),
    "settings-account": ("builder", lambda s: "/settings/?section=account"),
    "admin-users": ("admin", lambda s: "/" + s["admin_url"] + "accounts/user/"),
    "new-project": ("builder", lambda s: "/new/"),
    "news": ("anon", lambda s: "/news/"),
    "news-post": ("anon", lambda s: "/news/shipmark-is-open/"),
    "how-proof-works": ("anon", lambda s: "/how-proof-works/"),
    "legal-privacy": ("anon", lambda s: "/legal/privacy/"),
    "admin": ("admin", lambda s: "/" + s["admin_url"]),
    # Added in upgrade part 2: the rest of the shared design (header menu, styleguide, forms, errors, community).
    "menu": ("builder", lambda s: "/explore/"),
    "project-owner": ("builder", lambda s: s["project_url"]),
    "support": ("anon", lambda s: "/support/"),
    "community": ("anon", lambda s: "/community/"),
    "community-board": ("anon", lambda s: s["community_board"]),
    "community-thread": ("builder", lambda s: s["community_thread"]),
    "community-new": ("builder", lambda s: "/community/new/"),
    "community-rules": ("anon", lambda s: "/community/rules/"),
    "community-notifications": ("builder", lambda s: "/community/notifications/"),
    "sign-in": ("anon", lambda s: "/login/"),
    "not-found": ("anon", lambda s: "/_dev/errors/404/"),  # the real 404 template (DEBUG shows Django's own page)
    "error-forbidden": ("anon", lambda s: "/_dev/errors/403/"),
    "error-server": ("anon", lambda s: "/_dev/errors/500/"),
    "error-bad-request": ("anon", lambda s: "/_dev/errors/400/"),
    "error-csrf": ("anon", lambda s: "/_dev/errors/csrf/"),
    "admin-login": ("anon", lambda s: "/" + s["admin_url"] + "login/"),
    "styleguide": ("anon", lambda s: "/styleguide/"),
    "admin-list": ("admin", lambda s: "/" + s["admin_url"] + "projects/project/"),
    # Added in upgrade part 3: the About page and the first page a new member sees (For You with "next steps").
    "about": ("anon", lambda s: "/about/"),
    "foryou-new": ("newcomer", lambda s: "/feed/"),
    # Added in upgrade part 6: owner insights (with data, one project, empty), email settings, unsubscribe page.
    "insights": ("builder", lambda s: "/settings/insights/"),
    "insights-project": ("builder", lambda s: "/settings/insights/?project=relaybox"),
    "insights-empty": ("newcomer", lambda s: "/settings/insights/"),
    "settings-notifications": ("builder", lambda s: "/settings/notifications/"),
    "unsubscribe": ("anon", lambda s: s["unsubscribe_url"]),
    "email-confirm": ("anon", lambda s: s["confirm_url"]),
    # Subscription: both periods, payment state, owner pages and the admin.
    "pricing": ("anon", lambda s: "/pricing/"),
    # polish/core-fixes: the page every Pro button leads to while billing is off.
    "coming-soon": ("anon", lambda s: "/billing/coming-soon/"),
    "pricing-month": ("newcomer", lambda s: "/pricing/?period=month"),
    "settings-billing": ("builder", lambda s: "/settings/billing/"),
    "settings-billing-free": ("newcomer", lambda s: "/settings/billing/"),
    "billing-thanks": ("builder", lambda s: "/billing/thanks/"),
    "billing-pending": ("newcomer", lambda s: "/billing/thanks/"),
    "billing-fake-checkout": ("newcomer", lambda s: s["fake_checkout_url"]),
    "billing-fake-portal": ("builder", lambda s: "/billing/fake/portal/"),
    "portfolio-pdf": ("builder", lambda s: "/settings/portfolio/"),
    "portfolio-locked": ("newcomer", lambda s: "/settings/portfolio/"),
    "legal-terms": ("anon", lambda s: "/legal/terms/"),
    "legal-cookies": ("anon", lambda s: "/legal/cookies/"),
    "account-delete": ("builder", lambda s: "/settings/delete/"),
    "project-delete": ("builder", lambda s: s["project_url"] + "delete/"),
    "moderation": ("admin", lambda s: "/mod/"),
    "support-sent": ("anon", lambda s: "/support/sent/"),
    "admin-billing-plans": ("admin", lambda s: "/" + s["admin_url"] + "billing/plan/"),
    "admin-billing-plan-add": ("admin", lambda s: "/" + s["admin_url"] + "billing/plan/add/"),
    "admin-billing-plan-edit": ("admin", lambda s: "/" + s["admin_url"] + f"billing/plan/{s['plan_id']}/change/"),
    "admin-billing-subscriptions": ("admin", lambda s: "/" + s["admin_url"] + "billing/subscription/"),
    "admin-billing-events": ("admin", lambda s: "/" + s["admin_url"] + "billing/billingevent/"),
}
# Pages that exist only with billing on. Pricing (a preview) and the portfolio PDF stay with billing off.
PAGES_WITH_BILLING = {page for page in PAGES if page.startswith(("billing-", "settings-billing", "pricing-month",
                                                                "portfolio-locked", "admin-billing-"))}
# Pages that exist only with billing off (with billing on they redirect to Pricing).
PAGES_WITHOUT_BILLING = {"coming-soon"}
PAGES_WITH_EMAIL = {"settings-notifications", "unsubscribe", "email-confirm"}
ROLES = ("anon", "builder", "newcomer", "admin")
# Pages that need no fixtures (a brand-new site, --empty).
EMPTY_OK = {"landing", "discover", "news", "how-proof-works", "about", "legal-privacy", "support", "community",
            "sign-in", "not-found", "styleguide", "foryou-empty", "pricing", "legal-terms", "legal-cookies",
            "builders", "community-rules", "error-forbidden", "error-server", "error-bad-request", "error-csrf"}
# Pages that answer with another status on purpose, and pages that need a step before the shot.
EXPECTED_STATUS = {}
# Console messages from vendor code that the project does not ship itself: Django admin's bundled jQuery adds an
# "unload" listener, which Chrome now reports. Listed in the report as "vendor", not counted as a problem.
VENDOR_NOTES = ("unload is not allowed",)
BEFORE_SHOT = {
    # The phone menu open (from 80em the open bar is shown instead and the menu button is hidden).
    "menu": "document.querySelectorAll('details.site-menu').forEach((d) => { d.open = true; });",
    "builders-filtered": "document.querySelector('#builders-filters-toggle').checked = true;",
    "profile-empty-owner": "document.querySelector('.profile-completion').open = true;",
}


# Environment variables for Django: dev settings and a separate database for screenshots (or an empty one with --empty).
def django_env(empty=False):
    env = dict(os.environ)
    env.update({
        "DJANGO_SETTINGS_MODULE": "config.settings.dev",
        "DATABASE_URL": f"sqlite:///{EMPTY_DB_PATH if empty else DB_PATH}",
        "DEBUG": "true",
        "SITE_URL": "http://localhost:8000",
        "COMMUNITY_ENABLED": os.getenv("SHIPMARK_SCREEN_COMMUNITY", "true"),
        "PYTHONUNBUFFERED": "1",
        # Part 6: the email settings and unsubscribe pages exist only with the flag (nothing is sent: console backend).
        "EMAIL_NOTIFICATIONS_ENABLED": os.getenv("SHIPMARK_SCREEN_EMAIL", "true"),
        "EMAIL_PROVIDER": "console",
        "BILLING_ENABLED": os.getenv("SHIPMARK_SCREEN_BILLING", "true"),
        "BILLING_PROVIDER": "fake",
        # Opened here only so the billing pages can be photographed (the site's default is closed).
        "BILLING_CHECKOUT_OPEN": os.getenv("SHIPMARK_SCREEN_CHECKOUT", "true"),
    })
    return env


# Run manage.py with the same variables and stop on an error.
def manage(*args, empty=False):
    subprocess.run([sys.executable, "manage.py", *args], cwd=ROOT, env=django_env(empty), check=True)


# An empty database (a new site without people or projects): fresh every time, migrations only.
def prepare_empty_database():
    OUT_ROOT.mkdir(exist_ok=True)
    if EMPTY_DB_PATH.exists():
        EMPTY_DB_PATH.unlink()
    print("Preparing an empty database (migrations only)...")
    manage("migrate", "--noinput", "-v", "0", empty=True)
    return {}


# Prepare the database: migrations, community test people, projects, an admin; return the state (addresses, sessions).
def prepare_database(reseed=False):
    OUT_ROOT.mkdir(exist_ok=True)
    if reseed:
        clean()
    if not DB_PATH.exists() or not STATE_PATH.exists():
        print("Preparing the screenshot database (first run takes a minute)...")
        manage("migrate", "--noinput", "-v", "0")
        manage("community_testdata", "seed", "--dataset", DATASET)
        subprocess.run([sys.executable, __file__, "--seed-fixtures"], cwd=ROOT, env=django_env(), check=True)
    else:
        manage("migrate", "--noinput", "-v", "0")  # new migrations of the branch (a no-op when up to date)
    # Sessions are made fresh on every run (they expire after two weeks).
    subprocess.run([sys.executable, __file__, "--make-sessions"], cwd=ROOT, env=django_env(), check=True)
    manage("backfill_hallmarks", "-v", "0")
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


# Start Django in this process (for steps that work with models directly).
def setup_django():
    sys.path.insert(0, str(ROOT))
    import django

    django.setup()


# Draw a simple app "screenshot" picture for a project card (Pillow, no outside files).
def fake_screenshot(title, hue):
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (1280, 800), (242, 240, 235))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1280, 64), fill=(22, 21, 15))
    draw.text((32, 22), title, fill=(242, 240, 235))
    draw.rectangle((0, 64, 240, 800), fill=(230, 227, 219))
    for row in range(6):
        draw.rectangle((24, 100 + row * 52, 200, 124 + row * 52), fill=(208, 204, 193))
    for col in range(3):
        x = 280 + col * 330
        draw.rectangle((x, 110, x + 300, 360), fill=hue)
        draw.rectangle((x, 390, x + 300, 700), fill=(255, 255, 255), outline=(218, 214, 203))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


# Create projects with check facts, a log, likes, a news post and an administrator (once).
def seed_fixtures():
    setup_django()
    from datetime import timedelta

    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.core.files.base import ContentFile
    from django.utils import timezone
    from django.utils.text import slugify

    from news.models import NewsPost
    from accounts import avatars
    from accounts.models import PinnedProject, ProfileLink
    from projects.images import clean_avatar, clean_cover, clean_screenshot
    from projects.models import BuildLogEntry, Project, Screenshot, Tag, Tool
    from social.models import Follow, Like
    from verification.models import DomainVerification, RepoLink, UptimeCheck

    User = get_user_model()
    now = timezone.now()
    people = list(User.objects.filter(email__endswith="@example.invalid", is_system_account=False).order_by("pk")[:6])
    if len(people) < 3:
        raise SystemExit("community_testdata created fewer than 3 people; cannot build the fixtures.")
    builder, second, third = people[0], people[1], people[2]
    for person in people:
        person.terms_version_accepted = settings.TERMS_VERSION
        person.terms_accepted_at = now - timedelta(days=10)
        person.save(update_fields=["terms_version_accepted", "terms_accepted_at"])
    # Create a filled-in profile and neighbouring cards with data of different lengths.
    builder.specialization = User.Specialization.FULL_STACK
    builder.contact_url = "mailto:builders@example.com"
    builder.location = "Kyiv, Ukraine"
    builder.about = "I build **small tools** for teams that ship every week."
    avatars.set_avatar(builder, clean_avatar(ContentFile(fake_screenshot("RB", (169, 183, 255)), name="avatar.png")),
                       User.AvatarSource.UPLOAD)
    avatars.set_cover(builder, clean_cover(ContentFile(fake_screenshot("Tools for small teams", (43, 61, 174)),
                                                       name="cover.png")))
    ProfileLink.objects.create(user=builder, url="https://relaybox.example.com")
    builder.skills.set([Tag.objects.get_or_create(slug=slugify(skill), defaults={"name": skill})[0]
                        for skill in ("python", "django", "cursor", "claude code")])
    second.status, second.specialization = User.Status.AVAILABLE_FOR_FREELANCE, User.Specialization.FRONTEND
    third.status, third.specialization = User.Status.BUILDING_OWN_PRODUCTS, User.Specialization.AI
    for person in (second, third):
        person.save(update_fields=["status", "specialization"])
    builder.headline = builder.headline or "Building small tools with AI"
    builder.status = "open_to_work"
    builder.preferred_language = ""  # pages follow the browser (English), so every run is comparable
    builder.save()

    tools = {tool.slug: tool for tool in Tool.objects.all()}
    specs = [
        # owner, name, tagline, days ago, live, steady, repo, tools, tags, shots
        (builder, "Relaybox", "Webhook inbox that replays failed deliveries.", 40, True, True, True,
         ["claude-code", "cursor"], ["devtools", "webhooks"], 3),
        (builder, "Tidy Invoices", "Turns email receipts into a clean monthly report.", 9, True, False, True,
         ["chatgpt"], ["finance"], 1),
        (builder, "Pocket Atlas", "Offline city notes for travellers.", 3, False, False, False,
         ["lovable"], ["travel"], 0),
        (second, "Quiet Standup", "Async standups for teams of three to ten.", 25, True, True, True,
         ["claude", "v0"], ["productivity"], 2),
        (third, "Spellbook CLI", "Shell snippets you can search by intent.", 14, False, False, True,
         ["aider"], ["cli", "devtools"], 1),
    ]
    first_project = None
    for index, (owner, name, tagline, days, live, steady, repo, tool_slugs, tag_names, shots) in enumerate(specs):
        launched = now - timedelta(days=days)
        slug = name.lower().replace(" ", "-")
        project = Project.objects.create(
            owner=owner, name=name, slug=slug, tagline=tagline, status=Project.Status.PUBLISHED,
            description=(f"**{name}** started as a weekend tool and kept growing.\n\n"
                         "- What it does: one clear job, done well.\n- Built in small steps, shipped early.\n"),
            live_url=f"https://{slug}.example.com/" if live or index == 2 else "",
            repo_full_name=f"{owner.username}/{slug}" if repo else "", launched_at=launched,
        )
        Project.objects.filter(pk=project.pk).update(created_at=launched)
        project.built_with.set([tools[s] for s in tool_slugs if s in tools])
        project.tags.set([Tag.objects.get_or_create(slug=t, defaults={"name": t})[0] for t in tag_names])
        for order in range(shots):
            content = clean_screenshot(ContentFile(fake_screenshot(f"{name} · view {order + 1}",
                                                                   (169, 183, 255) if order % 2 == 0 else (43, 61, 174)),
                                                   name="shot.png"))
            Screenshot.objects.create(project=project, image=content, order=order)
        if repo:
            RepoLink.objects.create(
                project=project, repo_full_name=project.repo_full_name, github_repo_id=900000 + index,
                github_owner_id=800000 + index, is_owner=True, user_commit_count=40 + index * 7,
                first_commit_at=launched - timedelta(days=20), last_commit_at=now - timedelta(days=1),
                repo_created_at=launched - timedelta(days=21), root_commit_sha=f"{index:040d}",
                root_commit_at=launched - timedelta(days=21), active_weeks=4 + index, checked_at=now - timedelta(days=1),
                earned_at=launched,
            )
        if live:
            host = f"{slug}.example.com"
            DomainVerification.objects.create(
                project=project, domain=host, domain_key=host, method="dns", token=f"screens-token-{index}",
                status=DomainVerification.Status.VERIFIED, verified_at=launched,
                last_confirmed_at=now - timedelta(days=2), last_checked_at=now - timedelta(days=2),
            )
            checks = []
            hours = min(days, 30) * 24
            for step in range(0, hours, 3 if steady else 12):
                at = now - timedelta(hours=step)
                ok = not (step % 97 == 0 and step)  # a rare failed check
                checks.append(UptimeCheck(project=project, checked_at=at, ok=ok, status_code=200 if ok else 503,
                                          response_ms=180 + step % 90))
            UptimeCheck.objects.bulk_create(checks)
        for back in (2, 6, 13)[: 1 + index % 3]:
            entry = BuildLogEntry.objects.create(project=project, text=f"Shipped a small fix to **{name}** and wrote the notes.")
            BuildLogEntry.objects.filter(pk=entry.pk).update(created_at=now - timedelta(days=back))
        if owner == builder and index < 2:
            PinnedProject.objects.create(user=builder, project=project, order=index)
        first_project = first_project or project

    for person in people[1:]:
        Follow.objects.get_or_create(follower=person, following=builder)
        Like.objects.get_or_create(user=person, project=first_project)
    Follow.objects.get_or_create(follower=builder, following=second)

    NewsPost.objects.create(
        title="Shipmark is open", slug="shipmark-is-open", pinned=True, published_at=now - timedelta(days=5),
        body="Shipmark is a public record of things people shipped with AI.\n\n"
             "Link a repository, verify your domain and let the uptime checks run: the marks come from facts we check.",
    )
    admin = User.objects.create_superuser("screens-admin", email="screens-admin@example.invalid", password=None)
    state = {
        "builder": builder.username, "admin": admin.username,
        "people_query": builder.username[:3],
        "project_url": first_project.get_absolute_url(),
        "profile_url": f"/u/{builder.username}/",
        "admin_url": settings.ADMIN_URL,
    }
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")
    print(f"Fixtures ready: builder @{builder.username}, project {state['project_url']}.")


# Create fresh sign-in sessions for the builder, a new person and the administrator and add them to the state file.
def make_sessions():
    setup_django()
    from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY, get_user_model
    from django.conf import settings
    from django.contrib.sessions.backends.db import SessionStore
    from django.urls import reverse

    from community.models import Thread

    state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    prepare_project_showcases(state)
    prepare_insights(state)
    User = get_user_model()
    if "newcomer" not in state:
        # A test person with no project and an empty profile: what a member sees right after signing up.
        newcomer = (User.objects.filter(email__endswith="@example.invalid", is_system_account=False, is_staff=False, projects=None)
                    .order_by("-pk").first())
        if newcomer is None:
            raise SystemExit("No test person without projects; run with --reseed.")
        newcomer.headline, newcomer.about, newcomer.avatar, newcomer.location = "", "", "", ""
        newcomer.save(update_fields=["headline", "about", "avatar", "location"])
        state["newcomer"] = newcomer.username
    prepare_billing(state)
    thread = Thread.objects.order_by("pk").first()
    state["community_thread"] = thread.get_absolute_url()
    state["community_board"] = reverse("community:board", args=[thread.board.slug])
    for role in ("builder", "newcomer", "admin"):
        user = User.objects.get(username=state[role])
        if user.terms_version_accepted:
            User.objects.filter(pk=user.pk).update(terms_version_accepted=settings.TERMS_VERSION)
        session = SessionStore()
        session[SESSION_KEY] = str(user.pk)
        session[BACKEND_SESSION_KEY] = "django.contrib.auth.backends.ModelBackend"
        session[HASH_SESSION_KEY] = user.get_session_auth_hash()
        session.create()
        state[f"{role}_session"] = session.session_key
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


# Refresh the showcase projects and dates, only in the separate screenshot database.
def prepare_project_showcases(state):
    from datetime import UTC, datetime, time, timedelta

    from django.utils import timezone

    from accounts.shipweek import week_start
    from projects.models import BuildLogEntry, Project
    from verification.models import DomainVerification, RepoLink, UptimeCheck

    now = timezone.now()
    monday = datetime.combine(week_start(now), time.min, UTC)
    relay = Project.objects.get(owner__username=state["builder"], slug="relaybox")
    Project.objects.filter(pk=relay.pk).update(
        featured_at=now, problem="Webhooks fail silently. Teams need to replay a delivery without digging through logs.",
        ai_usage="I used **Claude Code** to draft the retry tests and Cursor to explore the event model.",
        hardest_part="Keeping retries idempotent after a timeout.", build_time=4, build_time_unit="days",
    )
    RepoLink.objects.filter(project=relay).update(total_commit_count=50, checked_at=now)
    DomainVerification.objects.filter(project=relay).update(last_confirmed_at=now)
    checks = [
        UptimeCheck(project=relay, checked_at=now - timedelta(hours=i * 3), ok=i % 83 != 82)
        for i in range(240)
    ]
    relay.uptime_checks.all().delete()
    UptimeCheck.objects.bulk_create(checks)
    sparse = Project.objects.get(owner=relay.owner, slug="pocket-atlas")
    Project.objects.filter(pk=sparse.pk).update(description="", live_url="", launched_at=monday)
    sparse.built_with.clear()
    collecting, _created = Project.objects.update_or_create(
        owner=relay.owner, slug="tiny-observatory",
        defaults={"name": "Tiny Observatory", "tagline": "A small dashboard for neighbourhood weather.",
                  "live_url": "https://tiny-observatory.example.com/", "status": Project.Status.PUBLISHED,
                  "launched_at": monday},
    )
    host = "tiny-observatory.example.com"
    DomainVerification.objects.update_or_create(
        project=collecting, domain=host,
        defaults={"domain_key": host, "token": "screens-tiny-observatory", "method": "dns",
                  "status": DomainVerification.Status.VERIFIED, "verified_at": monday, "last_confirmed_at": now},
    )
    collecting.uptime_checks.all().delete()
    UptimeCheck.objects.bulk_create([
        UptimeCheck(project=collecting, checked_at=now - timedelta(hours=i), ok=True) for i in range(8)
    ])
    entry = relay.log_entries.first()
    BuildLogEntry.objects.filter(pk=entry.pk).update(created_at=monday)
    state.update(sparse_project_url=sparse.get_absolute_url(), collecting_project_url=collecting.get_absolute_url())


# Insight counters over 12 weeks for the builder, email settings and an unsubscribe link (screenshot database only).
def prepare_insights(state):
    from datetime import timedelta

    from django.urls import reverse
    from django.utils import timezone

    from emails.models import EmailPreferences
    from emails.tokens import confirm_token, unsubscribe_token
    from insights.models import InsightCounter
    from insights.track import week_start
    from projects.models import Project

    from accounts.models import User

    builder = User.objects.get(username=state["builder"])
    this_week = week_start(timezone.now().date())
    InsightCounter.objects.filter(owner=builder).delete()
    projects = list(Project.objects.filter(owner=builder, status=Project.Status.PUBLISHED).order_by("pk"))
    rows = []
    for back in range(12):
        week = this_week - timedelta(weeks=back)
        rows.append(InsightCounter(kind="profile_view", owner=builder, week_start=week, count=34 - back * 2 + (back % 3) * 5))
        rows.append(InsightCounter(kind="contact_click", owner=builder, week_start=week, count=(12 - back) % 4))
        for index, project in enumerate(projects):
            rows.append(InsightCounter(kind="project_view", owner=builder, project=project, week_start=week,
                                       count=max(0, 20 - index * 6 - back + (back % 2) * 4)))
            rows.append(InsightCounter(kind="live_click", owner=builder, project=project, week_start=week,
                                       count=max(0, 6 - index * 2 - back // 3)))
    InsightCounter.objects.bulk_create(rows)
    address = "notifications@example.invalid"
    EmailPreferences.objects.update_or_create(
        user=builder, defaults={"digest": True, "new_followers": True, "custom_email": address},
    )
    state["unsubscribe_url"] = reverse("emails:unsubscribe", args=[unsubscribe_token(builder.pk, "digest")])
    state["confirm_url"] = reverse("emails:confirm", args=[confirm_token(builder.pk, address)])


# Prepare a confirmed fake plan, a paying owner and a test payment link for a free account.
def prepare_billing(state):
    from django.contrib.auth import get_user_model
    from django.core.management import call_command

    from billing import flags, services
    from billing.models import Plan
    from billing.providers import fake

    if not flags.enabled():
        return
    call_command("seed_fake_billing", stdout=sys.stdout)
    users = get_user_model().objects
    builder, newcomer = users.get(username=state["builder"]), users.get(username=state["newcomer"])
    plan = Plan.objects.get(code="pro")
    state["plan_id"] = plan.pk
    if not services.live_subscription(builder):
        data = fake.new_subscription_data(builder, plan, "year", f"fake_cus_{builder.pk}")
        fake.deliver("subscription", "subscription.created", data)
    if not builder.profile_accent:
        builder.profile_accent = builder.Accent.TEAL
        builder.save(update_fields=["profile_accent"])
    state["fake_checkout_url"] = services.begin_checkout(
        newcomer, plan, "month", "fake", success_url="", cancel_url="",
    )


# Delete the screenshot database and every file it created in media/.
def clean():
    if DB_PATH.exists():
        subprocess.run([sys.executable, __file__, "--delete-files"], cwd=ROOT, env=django_env(), check=False)
    for path in (DB_PATH, STATE_PATH):
        if path.exists():
            path.unlink()
            print(f"Deleted {path.relative_to(ROOT)}")


# Delete from media/ only the files that rows of the screenshot database point to.
def delete_files():
    setup_django()
    from django.apps import apps
    from django.db.models import FileField

    removed = 0
    for model in apps.get_models():
        fields = [f for f in model._meta.get_fields() if isinstance(f, FileField)]
        for field in fields:
            for name in model._default_manager.exclude(**{field.name: ""}).values_list(field.name, flat=True):
                storage = field.storage
                if name and storage.exists(name):
                    storage.delete(name)
                    removed += 1
    print(f"Removed {removed} media file(s) made for the screenshots.")


# Start runserver in the background and wait until the page answers.
def start_server(port, empty=False):
    process = subprocess.Popen(
        [sys.executable, "manage.py", "runserver", f"localhost:{port}", "--noreload"],
        cwd=ROOT, env=django_env(empty), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )
    for _attempt in range(60):
        try:
            with urllib.request.urlopen(f"http://localhost:{port}/robots.txt", timeout=2):
                return process
        except OSError:
            time.sleep(0.5)
    stop_server(process)
    raise SystemExit("runserver did not start within 30 seconds.")


# Stop the server together with all its child processes.
def stop_server(process):
    if process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)


# Take all the screenshots and write a report; return the number of problems.
def shoot(folder, state, port, pages, sizes, themes, fold=False, language="en"):
    from playwright.sync_api import sync_playwright

    out = OUT_ROOT / folder
    out.mkdir(parents=True, exist_ok=True)
    base = f"http://localhost:{port}"
    lines, problems = [], 0
    with sync_playwright() as pw:
        # The full Chromium build in new headless mode (python -m playwright install chromium).
        browser = pw.chromium.launch(channel="chromium")
        try:
            for theme in themes:
                for width, height in sizes:
                    for role in ROLES:
                        todo = [p for p in pages if PAGES[p][0] == role]
                        if not todo:
                            continue
                        context = browser.new_context(
                            viewport={"width": width, "height": height},
                            color_scheme=theme, reduced_motion="reduce", locale=language,
                            has_touch=bool(AUDIT and width <= 1024),
                        )
                        # The site keeps the theme choice in localStorage; unfold (admin) follows its own key.
                        context.add_init_script(
                            f"try {{ localStorage.setItem('theme', '{theme}'); "
                            f"localStorage.setItem('adminTheme', JSON.stringify('{theme}')); }} catch (e) {{}}")
                        context.add_cookies([{"name": "django_language", "value": language, "url": base}])
                        if role != "anon":
                            context.add_cookies([{"name": "sessionid", "value": state[f"{role}_session"],
                                                  "url": base}])
                        size = f"{width}x{height}" if height != HEIGHTS.get(width, 900) else str(width)
                        for page_id in todo:
                            problems += shoot_one(context, base, state, page_id, size, theme, out, lines, fold, language)
                        context.close()
        finally:
            browser.close()
    (out / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved {len(lines)} screenshots to {out.relative_to(ROOT)} ({problems} with problems, see report.txt).")
    return problems


# Open one page, save the PNG (and the first screen with --fold), record status, errors, scroll and height.
def shoot_one(context, base, state, page_id, size, theme, out, lines, fold=False, language="en"):
    page = context.new_page()
    errors = []
    page.on("console", lambda msg: errors.append(msg.text) if msg.type in {"error", "warning"} else None)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    url = base + PAGES[page_id][1](state)
    response = page.goto(url, wait_until="load")
    shown = page.locator("html").get_attribute("lang")
    if (shown or "").lower() != language.lower():
        errors.append(f"Expected {language} but page declares {shown}")
    # Lazy images would stay empty in a full-page shot: load them all, then wait for them and the fonts.
    page.evaluate("""async () => {
        document.querySelectorAll('img[loading="lazy"]').forEach((img) => { img.loading = "eager"; });
        await Promise.all([...document.images].map((img) => img.complete ? null
            : new Promise((done) => { img.addEventListener("load", done); img.addEventListener("error", done); })));
        if (document.fonts) await document.fonts.ready;
    }""")
    if page_id in BEFORE_SHOT:
        page.evaluate(BEFORE_SHOT[page_id])
        page.wait_for_timeout(300)
    overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    height = page.evaluate("document.documentElement.scrollHeight")
    name = f"{page_id}-{size}-{theme}.png"
    # The admin is a third-party theme with its own 16px padding: it is checked for page scroll only.
    in_admin = url.removeprefix(base).startswith("/" + state.get("admin_url", "admin/"))
    audit = page.evaluate(AUDIT_JS) if AUDIT and not in_admin else {"edge": [], "tap": []}
    if not NO_PNG:
        page.screenshot(path=str(out / name), full_page=True)
    if fold and not NO_PNG:
        page.screenshot(path=str(out / name.replace(".png", "-fold.png")), full_page=False)
    status = response.status if response else 0
    is_admin = url.removeprefix(base).startswith("/" + state.get("admin_url", "admin/"))
    if not is_admin and response:
        csp = response.headers.get("content-security-policy", "")
        if "script-src 'self'" not in csp or "'unsafe-inline'" in csp:
            errors.append("Missing or permissive CSP on a site page")
    expected = EXPECTED_STATUS.get(page_id, 200)
    errors = [e for e in errors if not (expected != 200 and "status of 404" in e)]  # the expected 404 itself
    vendor = [e for e in errors if is_admin and any(note in e for note in VENDOR_NOTES)]
    errors = [e for e in errors if e not in vendor]
    bad = status != expected or errors or overflow > 0 or audit["edge"] or audit["tap"]
    lines.append(f"{'PROBLEM' if bad else 'ok':7} {name:40} status={status} overflow={overflow}px height={height}px"
                 + (f" console={errors[:3]}" if errors else "") + (f" vendor={vendor[:1]}" if vendor else "")
                 + (f" edge={audit['edge'][:4]}" if audit["edge"] else "") + (f" tap={audit['tap'][:4]}" if audit["tap"] else ""))
    page.close()
    return 1 if bad else 0


# A signed-in person sees their saved language before the cookie, so the screenshot accounts keep none: every page then
# follows the language cookie of the run (only in the separate screenshot database).
def clear_account_languages(state):
    names = [state[role] for role in ("builder", "newcomer", "admin") if state.get(role)]
    code = f"from accounts.models import User; User.objects.filter(username__in={names!r}).update(preferred_language='')"
    manage("shell", "-c", code)


# Parse a size "390" or "390x844" into (width, height).
def parse_size(text):
    width, _x, height = text.lower().partition("x")
    return int(width), int(height) if height else HEIGHTS.get(int(width), 900)


# Parse the command line arguments and run the needed step.
def main():
    parser = argparse.ArgumentParser(description="Screenshots of the main pages (local only).")
    parser.add_argument("folder", nargs="?", help="Folder under .upgrade-screens/, e.g. before or after-part-3")
    parser.add_argument("--only", help="Comma-separated page ids: " + ", ".join(PAGES))
    parser.add_argument("--widths", help="Comma-separated widths or WIDTHxHEIGHT sizes (default 360,390,768,1024,1280,1440)")
    parser.add_argument("--languages", help="Comma-separated language codes, or all for every content language")
    parser.add_argument("--fold", action="store_true", help="Also save the first screen only (-fold.png)")
    parser.add_argument("--audit", action="store_true", help="Check screen-edge spacing and tap targets on every page")
    parser.add_argument("--no-png", action="store_true", help="Do not save the pictures (for fast audits)")
    parser.add_argument("--empty", action="store_true", help="Use a fresh empty database (no people, no projects)")
    parser.add_argument("--themes", help="light, dark or light,dark (default both)")
    parser.add_argument("--billing-off", action="store_true", help="Capture the site with billing disabled")
    parser.add_argument("--email-off", action="store_true", help="Capture the site with email notifications disabled")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--reseed", action="store_true", help="Rebuild the screenshot database first")
    parser.add_argument("--clean", action="store_true", help="Delete the screenshot database and its media files")
    parser.add_argument("--seed-fixtures", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--make-sessions", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--delete-files", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.seed_fixtures:
        return seed_fixtures()
    if args.make_sessions:
        return make_sessions()
    if args.delete_files:
        return delete_files()
    if args.clean:
        return clean()
    if not args.folder:
        parser.error("give a folder name, e.g. before")
    global AUDIT, NO_PNG
    AUDIT, NO_PNG = args.audit, args.no_png

    pages = args.only.split(",") if args.only else list(PAGES)
    unknown = [p for p in pages if p not in PAGES]
    if unknown:
        parser.error(f"unknown page id(s): {', '.join(unknown)}")
    if args.billing_off:
        os.environ["SHIPMARK_SCREEN_BILLING"] = "false"
        pages = [page for page in pages if page not in PAGES_WITH_BILLING]
    else:
        pages = [page for page in pages if page not in PAGES_WITHOUT_BILLING]
    if args.email_off:
        os.environ["SHIPMARK_SCREEN_EMAIL"] = "false"
        pages = [page for page in pages if page not in PAGES_WITH_EMAIL]
    if args.folder == "audit-final" and not args.widths:
        args.widths = "360,390,768,1440"
    sizes = [parse_size(w) for w in args.widths.split(",")] if args.widths else [(w, HEIGHTS[w]) for w in WIDTHS]
    themes = args.themes.split(",") if args.themes else list(THEMES)
    if args.empty:
        skipped = [p for p in pages if p not in EMPTY_OK]
        pages = [p for p in pages if p in EMPTY_OK]
        if skipped:
            print(f"--empty: skipped pages that need the fixtures: {', '.join(skipped)}")

    available = sorted(path.name for path in (ROOT / "content").iterdir() if (path / "terms.md").is_file())
    requested = args.languages or ("all" if args.folder == "audit-final" else "en")
    languages = available if requested == "all" else requested.split(",")
    if set(languages) - set(available):
        parser.error("unknown language")

    state = prepare_empty_database() if args.empty else prepare_database(reseed=args.reseed)
    if not args.empty:
        clear_account_languages(state)
    server = start_server(args.port, empty=args.empty)
    try:
        problems = 0
        for language in languages:
            folder = f"{args.folder}/{language}" if args.languages or args.folder == "audit-final" else args.folder
            problems += shoot(folder, state, args.port, pages, sizes, themes, fold=args.fold, language=language)
        return int(bool(problems))
    finally:
        stop_server(server)
        print("runserver stopped.")


if __name__ == "__main__":
    sys.exit(main())
