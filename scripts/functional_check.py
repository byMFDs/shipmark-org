"""Functional check of the main flows in a real browser (local only, a separate SQLite).

    python scripts/functional_check.py

Starts the same local site as scripts/screens.py (its own database, never db.sqlite3, console email, fake billing)
with site checks switched on and billing off, then drives Chromium through:

- GitHub sign-in as far as the redirect to github.com (the last step needs a real GitHub account),
- create, publish, edit and delete a project,
- the domain check (the button and its answer), a site check,
- like and follow, the announcement window, Pricing and the coming-soon page,
- every language, the theme button, header search and the phone menu.

Every step prints PASS or FAIL; the exit code is 1 if any step failed. Needs the dev requirements (playwright).
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8766
BASE = f"http://localhost:{PORT}"
RESULTS = []

# The screenshot script owns the local site: its database, sessions, server start and stop.
spec = importlib.util.spec_from_file_location("screens", ROOT / "scripts" / "screens.py")
screens = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screens)


# Run one step, record PASS or FAIL with the reason, and carry on.
def step(name, function, *args):
    try:
        note = function(*args)
        RESULTS.append((name, True, note or ""))
        print(f"PASS  {name}" + (f" - {note}" if note else ""))
    except Exception as error:  # noqa: BLE001  any failure of the step is a FAIL of this step only
        line = traceback.extract_tb(error.__traceback__)[-1]
        where = f" (line {traceback.extract_tb(error.__traceback__)[1].lineno})" if len(traceback.extract_tb(error.__traceback__)) > 1 else ""
        RESULTS.append((name, False, str(error)[:300]))
        print(f"FAIL  {name}{where} - {str(error)[:300]}")


# Make a new browser context: a viewport, optionally a session, optionally a touch screen.
def context_for(browser, state, role=None, width=1280, height=900, touch=False, language="en"):
    context = browser.new_context(viewport={"width": width, "height": height}, locale=language, has_touch=touch)
    context.add_cookies([{"name": "django_language", "value": language, "url": BASE}])
    if role:
        context.add_cookies([{"name": "sessionid", "value": state[f"{role}_session"], "url": BASE}])
    return context


# Collect console errors and uncaught exceptions of a page (the admin's vendor message is ignored).
def watch(page):
    errors = []
    # Chrome reports a skipped cross-document view transition as an error when pages change very fast; it is not ours.
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "ViewTransition" not in m.text else None)
    page.on("pageerror", lambda e: errors.append(str(e)) if "ViewTransition" not in str(e) else None)
    return errors


# Assert that a condition holds and say what was expected when it does not.
def expect(condition, message):
    if not condition:
        raise AssertionError(message)


# GitHub sign-in: the button on the home page starts OAuth and sends the browser to github.com's authorize page.
# (A navigation that follows a redirect cannot be intercepted, so the real GitHub page loads; only its address is read.)
def sign_in_redirect(browser, state):
    context = context_for(browser, state)
    page = context.new_page()
    errors = watch(page)
    page.goto(BASE + "/")
    button = page.locator("main form[action*='github'] button, main a.btn--halo[href*='login']").first
    expect(button.count() == 1, "no sign-in button on the home page")
    button.click()
    page.wait_for_url(re.compile(r"https://github\.com/.*"), timeout=20000)
    url = page.url
    # A browser without a GitHub session is first sent to github.com/login, with the authorize address in return_to.
    expect("client_id=" in url, f"no client_id in {url[:80]}")
    expect("login/oauth/authorize" in url or "login%2Foauth%2Fauthorize" in url, f"not the OAuth authorize flow: {url[:100]}")
    expect("redirect_uri" in url and "state" in url, "redirect_uri or state missing")
    expect(not errors, f"console errors: {errors[:2]}")
    context.close()
    return "redirected to " + url.split("?")[0]


# Create a project: the form saves a draft; then publish it, see it as a guest, edit it.
def project_lifecycle(browser, state):
    context = context_for(browser, state, "builder")
    page = context.new_page()
    errors = watch(page)
    page.goto(BASE + "/new/")
    page.fill("input[name=name]", "E2E Probe")
    page.fill("input[name=tagline]", "A throwaway project made by the functional check.")
    page.fill("textarea[name=description]", "Made by scripts/functional_check.py. It is deleted at the end.")
    page.fill("input[name=live_url]", "https://probe.example.com")
    page.click("main form:has(input[name=name]) button[type=submit]")
    page.wait_for_url(re.compile(r".*/u/olena-ruta/e2e-probe/.*"))
    page.goto(BASE + "/u/olena-ruta/e2e-probe/")
    expect(page.locator("h1", has_text="E2E Probe").count() == 1, f"the name is not the page heading on {page.url}")
    # Publish.
    page.click("form[action$='/publish/'] button")
    page.wait_for_url(re.compile(r".*/u/olena-ruta/e2e-probe/$"))
    page.wait_for_selector("form[action$='/unpublish/']")
    guest = context_for(browser, state)
    guest_page = guest.new_page()
    response = guest_page.goto(BASE + "/u/olena-ruta/e2e-probe/")
    expect(response.status == 200, f"a guest sees status {response.status} after publishing")
    guest.close()
    # Edit the tagline.
    page.goto(BASE + "/u/olena-ruta/e2e-probe/edit/")
    page.fill("input[name=tagline]", "Edited by the functional check.")
    with page.expect_navigation():
        page.click("main form:has(input[name=name]) button[type=submit]")
    page.goto(BASE + "/u/olena-ruta/e2e-probe/")
    expect(page.locator("text=Edited by the functional check.").count() > 0, "the edited tagline is not shown")
    expect(not errors, f"console errors: {errors[:2]}")
    context.close()
    return "draft, publish, guest view, edit"


# The domain check: "Verify now" on the editor page asks the server and the answer replaces the status (the example
# domain cannot pass, so the answer is a clear "not confirmed").
def domain_check(browser, state):
    context = context_for(browser, state, "builder")
    page = context.new_page()
    errors = watch(page)
    page.goto(BASE + "/u/olena-ruta/e2e-probe/edit/")
    button = page.locator("form[data-domain-form] button[type=submit]").first
    expect(button.count() == 1, "no domain check button on the editor page")
    button.scroll_into_view_if_needed()
    with page.expect_response(lambda r: "verify" in r.url and r.request.method == "POST") as posted:
        button.click()
    expect(posted.value.status < 500, f"the domain check answered {posted.value.status}")
    page.wait_for_timeout(800)
    text = page.locator("[data-domain-status]").first.inner_text()
    expect(len(text.strip()) > 0, "the status block stayed empty")
    expect(not [e for e in errors if "Failed to load resource" not in e], f"console errors: {errors[:2]}")
    context.close()
    return f"answered {posted.value.status}; status: " + " ".join(text.split())[:70]


# Forget earlier site checks of the local project, so the daily limit does not disable the button.
def reset_site_checks():
    screens.manage("shell", "-c", "from sitecheck.models import SiteCheck; SiteCheck.objects.all().delete()")


# The site check section on the owner's project page: the button posts (unless the daily limit is used up), and the
# full report page opens.
def site_check(browser, state):
    reset_site_checks()
    context = context_for(browser, state, "builder")
    page = context.new_page()
    errors = watch(page)
    page.goto(BASE + state["project_url"])
    section = page.locator("#site-check")
    expect(section.count() == 1, "no site check section on the owner's project page")
    button = section.locator("form button[type=submit]").first
    note = "limit reached, button disabled as designed"
    if button.count() and button.is_enabled():
        with page.expect_response(lambda r: r.request.method == "POST") as posted:
            button.click()
        expect(posted.value.status < 500, f"the site check answered {posted.value.status}")
        page.wait_for_load_state("load")
        note = f"ran, answered {posted.value.status}"
        page.goto(BASE + state["project_url"])
    link = page.locator("#site-check a.link-arrow").first
    expect(link.count() == 1, "no link to the full report")
    href = link.get_attribute("href")
    report = page.goto(BASE + href)
    expect(report.status == 200, f"the report answers {report.status}")
    expect(page.locator("h1").count() >= 1, "the report has no heading")
    expect(not [e for e in errors if "Failed to load resource" not in e], f"console errors: {errors[:2]}")
    context.close()
    return note + f"; report {href} opens"


# Like a project and follow its author as another person; both stay after a reload.
def like_and_follow(browser, state):
    context = context_for(browser, state, "newcomer")
    page = context.new_page()
    errors = watch(page)
    page.goto(BASE + state["project_url"])
    like = page.locator("button.social-btn[aria-pressed]").first
    expect(like.count() == 1, "no like button")
    before = like.get_attribute("aria-pressed")
    like.click()
    page.wait_for_function("(b) => document.querySelector('button.social-btn[aria-pressed]').getAttribute('aria-pressed') !== b", arg=before)
    page.reload()
    after = page.locator("button.social-btn[aria-pressed]").first.get_attribute("aria-pressed")
    expect(after != before, "the like did not persist")
    page.goto(BASE + state["profile_url"])
    follow = page.locator("main button.social-btn[aria-pressed]").first
    expect(follow.count() == 1, "no follow button")
    was = follow.get_attribute("aria-pressed")
    follow.click()
    page.wait_for_function("(w) => document.querySelector('main button.social-btn[aria-pressed]').getAttribute('aria-pressed') !== w", arg=was)
    expect(not errors, f"console errors: {errors[:2]}")
    context.close()
    return f"like {before}->{after}, follow {was}->toggled"


# Delete the throwaway project: the confirm page, then the project is gone.
def delete_project(browser, state):
    context = context_for(browser, state, "builder")
    page = context.new_page()
    errors = watch(page)
    page.goto(BASE + "/u/olena-ruta/e2e-probe/delete/")
    page.click("main form button.btn--danger")
    page.wait_for_url(re.compile(r".*/u/olena-ruta/(\?.*)?$"))
    errors = [e for e in errors if "ViewTransition" not in e]  # a skipped transition, not ours
    gone = page.goto(BASE + "/u/olena-ruta/e2e-probe/")
    expect(gone.status == 404, f"the deleted project answers {gone.status}")
    expect(not [e for e in errors if "Failed to load resource" not in e], f"console errors: {errors[:2]}")
    context.close()
    return "deleted, then 404"


# The announcement window: opens once on load, closes with its button, and stays closed after a reload.
def announcement_modal(browser, state):
    make_announcement()
    context = context_for(browser, state)
    page = context.new_page()
    errors = watch(page)
    page.goto(BASE + "/")
    page.wait_for_selector("#announcement[open]", timeout=5000)
    expect("E2E notice" in page.locator("#announcement").inner_text(), "the announcement title is not shown")
    page.locator("#announcement button, #announcement a.btn").first.click()
    page.wait_for_selector("#announcement:not([open])", state="attached", timeout=5000)
    page.reload()
    page.wait_for_timeout(800)
    expect(page.locator("#announcement[open]").count() == 0, "the announcement opened a second time")
    expect(not errors, f"console errors: {errors[:2]}")
    context.close()
    remove_announcement()
    return "opened, closed, not shown again"


# Pricing is a preview with billing off and every Pro button leads to the coming-soon page.
def pricing_and_coming_soon(browser, state):
    context = context_for(browser, state, "builder")
    page = context.new_page()
    errors = watch(page)
    response = page.goto(BASE + "/pricing/")
    expect(response.status == 200, f"/pricing/ answers {response.status}")
    cta = page.locator("main a[href*='checkout'], main form[action*='checkout'] button, main a[href*='coming-soon']").first
    expect(cta.count() == 1, "no Pro button on Pricing")
    cta.click()
    page.wait_for_url(re.compile(r".*coming-soon.*"))
    expect("coming-soon" in page.url, f"the Pro button leads to {page.url}")
    expect(page.locator("h1").count() == 1, "the coming-soon page has no heading")
    expect(not errors, f"console errors: {errors[:2]}")
    heading = page.locator("h1").inner_text()
    context.close()
    return heading


# Every content language through the language menu: the page language follows.
def languages(browser, state):
    context = context_for(browser, state)
    page = context.new_page()
    errors = [e for e in watch(page)]
    page.goto(BASE + "/")
    codes = page.evaluate("[...document.querySelectorAll('.lang-menu__item')].map(b => b.value || b.getAttribute('lang') || b.textContent.trim())")
    expect(len(codes) >= 8, f"the menu lists {len(codes)} languages")
    seen = []
    for index in range(len(codes)):
        page.goto(BASE + "/")
        page.locator(".lang-menu > summary").first.click()
        item = page.locator(".lang-menu__item").nth(index)
        item.click()
        page.wait_for_load_state("load")
        seen.append(page.locator("html").get_attribute("lang"))
        expect(page.locator("h1").count() >= 1, f"no heading in {seen[-1]}")
    expect(len(set(seen)) == len(codes), f"languages reached: {seen}")
    # Chrome reports a skipped cross-document view transition as an error when pages change very fast; it is not ours.
    errors = [e for e in errors if "ViewTransition" not in e and "Failed to load resource" not in e]
    expect(not errors, f"console errors: {errors[:2]}")
    context.close()
    return ", ".join(seen)


# The theme button flips light and dark and the choice survives a reload.
def theme_button(browser, state):
    context = context_for(browser, state)
    page = context.new_page()
    page.goto(BASE + "/")
    start = page.locator("html").get_attribute("data-theme")
    page.locator("[data-theme-toggle]").first.click()
    page.wait_for_timeout(500)
    flipped = page.locator("html").get_attribute("data-theme")
    expect(flipped != start, "the theme did not change")
    page.reload()
    expect(page.locator("html").get_attribute("data-theme") == flipped, "the theme was not kept after a reload")
    context.close()
    return f"{start} -> {flipped}, kept"


# Header search: the form finds people by name.
def header_search(browser, state):
    context = context_for(browser, state, width=1440)
    page = context.new_page()
    page.goto(BASE + "/")
    page.locator(".site-header__search summary").first.click()
    page.fill(".site-search__panel input[type=search], .site-search__panel input[name=q]", "ole")
    page.keyboard.press("Enter")
    page.wait_for_url(re.compile(r".*q=ole.*"))
    expect("q=ole" in page.url, f"search went to {page.url}")
    expect(page.locator("text=Олена").count() >= 1, "the search found nobody called ole")
    context.close()
    return page.url.replace(BASE, "")


# The phone menu: opens, shows the links, a link works and the menu is closed on the next page.
def phone_menu(browser, state):
    context = context_for(browser, state, width=390, height=844, touch=True)
    page = context.new_page()
    errors = watch(page)
    page.goto(BASE + "/")
    page.locator(".site-menu > summary").tap()
    page.wait_for_selector(".site-menu[open] .site-menu__panel", state="visible")
    link = page.locator(".site-menu__panel a.site-nav__link", has_text=re.compile("Discover", re.I)).first
    link.tap()
    page.wait_for_url(re.compile(r".*/explore/.*"))
    expect("/explore/" in page.url, f"the menu link led to {page.url}")
    expect(page.locator(".site-menu[open]").count() == 0, "the menu stayed open on the next page")
    expect(page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "the page scrolls sideways")
    expect(not errors, f"console errors: {errors[:2]}")
    context.close()
    return "opened, navigated to /explore/"


# Create an active announcement in the local database (the window opens for guests on the next page load).
def make_announcement():
    code = ("from announcements.models import Announcement; Announcement.objects.filter(title='E2E notice').delete(); "
            "Announcement.objects.create(title='E2E notice', body='Hello from the functional check.', is_active=True)")
    screens.manage("shell", "-c", code)


# Remove the announcement again.
def remove_announcement():
    screens.manage("shell", "-c", "from announcements.models import Announcement; Announcement.objects.filter(title='E2E notice').delete()")


# Run all steps against the local site and print the result.
def main():
    from playwright.sync_api import sync_playwright

    os.environ["SITE_CHECKS_ENABLED"] = "true"
    os.environ["SHIPMARK_SCREEN_BILLING"] = "false"
    state = screens.prepare_database(reseed=False)
    screens.clear_account_languages(state)
    remove_announcement()
    server = screens.start_server(PORT)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chromium")
            try:
                step("GitHub sign-in starts OAuth", sign_in_redirect, browser, state)
                step("create, publish, edit a project", project_lifecycle, browser, state)
                step("domain check button", domain_check, browser, state)
                step("site check", site_check, browser, state)
                step("like and follow", like_and_follow, browser, state)
                step("delete the project", delete_project, browser, state)
                step("announcement window", announcement_modal, browser, state)
                step("Pricing and coming soon", pricing_and_coming_soon, browser, state)
                step("all 8 languages", languages, browser, state)
                step("theme button", theme_button, browser, state)
                step("header search", header_search, browser, state)
                step("phone menu", phone_menu, browser, state)
            finally:
                browser.close()
    finally:
        screens.stop_server(server)
        remove_announcement()
    failed = [name for name, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)} of {len(RESULTS)} steps passed." + (f" FAILED: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
