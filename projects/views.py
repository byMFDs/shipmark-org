"""Project pages and actions: create, edit, publish, checks, screenshots, log."""
import math
from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponseForbidden, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_http_methods, require_POST
from django.views.decorators.http import require_safe

from accounts.features import INSIGHTS_PROJECTS, can_use
from accounts.github import github_id as github_user_id
from accounts.profile import dated_marks
from accounts.roles import can_write
from config.site import absolute_url
from insights.models import InsightCounter
from insights.track import track
from moderation.pages import write_blocked_message
from moderation.visibility import banned
from pages import og

from config.ratelimit import claim_cooldown, cooldown_left, is_limited, limited_for, rate_limit_reached, release_cooldown
from verification import domain as domains
from verification.models import DomainVerification
from sitecheck import flags as site_check_flags
from sitecheck import service as site_check
from social.queries import like_state, project_rows, published_projects
from verification.repo import AUTHORED, FORK, TOKEN_FILE, RepoCheckError, repo_token_for, run_check
from verification.uptime import STEADY_MIN_CHECKS, uptime_summary, with_uptime

from .forms import BuildLogForm, ProjectForm
from .badges import embed_snippets
from .images import clean_screenshot
from .models import LOG_ENTRIES_PER_DAY, MAX_SCREENSHOTS, BuildLogEntry, Project, Screenshot
from .proof import checked_facts, commit_share
from .rendering import MAX_LENGTH, render_user_markdown

LOG_SHOWN = 50  # entries on the project page

TOO_MANY = _("Too many changes in a short time. Try again in a few minutes.")


# The response for people who cannot post.
def _locked(request):
    """The response for people who cannot post.

    Suspended and muted users can read but not write (accounts.roles.can_write)."""
    return HttpResponseForbidden(write_blocked_message(request.user))


# Decorator: the project from the address, only your own (otherwise 404).
def owner_project(view=None, *, cleanup=False):
    """Decorator: the project from the address, only your own (otherwise 404).

    Loads the project from the URL and makes sure it is the signed-in user's.

    Anyone else gets a 404, the same as for a project that does not exist, so URLs
    cannot be used to find out which drafts exist. Used on every owner-only view.
    POST needs `can_write`; a project removed by moderators accepts no changes. `cleanup=True` (delete,
    unpublish) stays open to muted owners and for removed projects: taking your own work down is allowed.
    Suspended owners (an admin decision) change nothing.
    """
    if view is None:
        return lambda v: owner_project(v, cleanup=cleanup)

    # Check ownership and the permission to change the project.
    @wraps(view)
    @login_required
    def wrapper(request, username, slug, *args, **kwargs):
        project = get_object_or_404(Project.objects.select_related("owner"), owner__username=username, slug=slug)
        if project.owner_id != request.user.pk:
            raise Http404
        if request.method == "POST":
            if request.user.is_suspended or (not cleanup and not can_write(request.user)):
                return _locked(request)
            if not cleanup and project.status == Project.Status.REMOVED:
                return HttpResponseForbidden(_("Moderators removed this project. It cannot be changed."))
        return view(request, project, *args, **kwargs)
    return wrapper


# ---------- Create, edit ----------

# Build the editor address with an optional anchor.
def _edit_url(project, anchor=""):
    return reverse("projects:edit", args=[project.owner.username, project.slug]) + anchor


# Upload limit: each picture counts separately.
def _uploads_limited(request, images):
    """Upload limit: each picture counts separately.

    One rate-limit hit per image (20 per hour per user), so several files count like several uploads."""
    return any([is_limited("screenshot_add", request.user.pk, limit=20, window=3600) for _image in images])


# Add checked pictures after the existing ones.
def store_screenshots(project, images):
    """Add checked pictures after the existing ones.

    Saves already validated images after the existing ones. Returns how many were stored.

    The project row is locked, so two parallel saves cannot both pass the limit (PostgreSQL; SQLite
    serializes writes anyway). Extra images over the limit are dropped, never stored.
    """
    if not images:
        return 0
    with transaction.atomic():
        Project.objects.select_for_update().get(pk=project.pk)
        count = project.screenshots.count()
        room = max(MAX_SCREENSHOTS - count, 0)
        for offset, content in enumerate(images[:room]):
            Screenshot.objects.create(project=project, image=content, order=count + offset)
    return min(len(images), room)


# Publish a draft (the owner cannot bring back a hidden project).
def _publish(project):
    """Publish a draft (the owner cannot bring back a hidden project).

    Only drafts can be published. A hidden project is a moderation decision; the owner cannot undo it."""
    if project.status != Project.Status.DRAFT:
        return False
    project.status = Project.Status.PUBLISHED
    project.launched_at = project.launched_at or timezone.now()
    project.save(update_fields=["status", "launched_at", "updated_at"])
    return True


# Creating a project.
@login_required
@require_http_methods(["GET", "POST"])
def new(request):
    """Creating a project."""
    form = ProjectForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        if not can_write(request.user):
            return _locked(request)
        if is_limited("project_create", request.user.pk, limit=10, window=3600):
            form.add_error(None, TOO_MANY)
        elif form.is_valid() and _uploads_limited(request, form.cleaned_data["screenshots"]):
            form.add_error("screenshots", TOO_MANY)
        elif form.is_valid():
            with transaction.atomic():
                project = form.save(owner=request.user)
                stored = store_screenshots(project, form.cleaned_data["screenshots"])
                published = "publish" in request.POST and _publish(project)
            if published:
                messages.success(request, _("Published."))
                return redirect(project)
            messages.success(request, _("Draft saved.") if stored else _("Draft saved. Add screenshots, then publish."))
            return redirect(_edit_url(project, "#screenshots" if stored else ""))
    return render(request, "projects/form.html", {"form": form, "project": None, "max_screenshots": MAX_SCREENSHOTS})


# Editing a project with screenshots and publishing.
@owner_project
@require_http_methods(["GET", "POST"])
def edit(request, project):
    """Editing a project with screenshots and publishing.

    Saves the fields and the chosen screenshots together. "Publish project" in the same form saves, then publishes."""
    screenshots = list(project.screenshots.all())
    form = ProjectForm(request.POST or None, request.FILES or None, instance=project,
                       existing_screenshots=len(screenshots))
    if request.method == "POST":
        if is_limited("project_edit", request.user.pk, limit=60, window=600):
            form.add_error(None, TOO_MANY)
        elif form.is_valid() and _uploads_limited(request, form.cleaned_data["screenshots"]):
            form.add_error("screenshots", TOO_MANY)
        elif form.is_valid():
            form.save()
            stored = store_screenshots(project, form.cleaned_data["screenshots"])
            if "publish" in request.POST and _publish(project):
                messages.success(request, _("Published."))
                return redirect(project)
            if stored:
                messages.success(request, ngettext(
                    "Changes saved. %(count)d screenshot added.", "Changes saved. %(count)d screenshots added.", stored,
                ) % {"count": stored})
                return redirect(_edit_url(project, "#screenshots"))
            messages.success(request, _("Changes saved."))
            return redirect(_edit_url(project))
    return render(request, "projects/form.html", {
        "form": form,
        "project": project,
        "screenshots": screenshots,
        "max_screenshots": MAX_SCREENSHOTS,
        "repo_link": _current_repo_link(project),
        "repo_wait": (_repo_wait_text(project, wait)
                      if project.repo_full_name and (wait := cooldown_left("repo_check", _repo_key(project))) else ""),
        "repo_token": repo_token_for(project) if project.repo_full_name else "",
        "repo_token_file": TOKEN_FILE,
        **_domain_context(project, domains.verification_for(project, create=True)),
    })


# Markdown preview for the editor.
@login_required
@require_POST
def preview(request):
    """Markdown preview for the editor.

    Markdown preview for the editor (JS). Same renderer as the project page."""
    if not can_write(request.user):
        return _locked(request)
    if is_limited("project_preview", request.user.pk, limit=120, window=600):
        return JsonResponse({"error": TOO_MANY}, status=429)
    text = request.POST.get("text", "")
    if len(text) > MAX_LENGTH:
        return HttpResponseBadRequest(_("The description is too long."))
    return JsonResponse({"html": render_user_markdown(text)})


# ---------- Repository check ----------

REPO_CHECK_COOLDOWN = 600       # seconds between checks of the same repository for one project
REPO_CHECKS_PER_HOUR = 6        # per project, any repository (typos, switching repositories)
REPO_CHECKS_PER_USER_HOUR = 20  # per person, all projects together: each check is several GitHub API calls


# Build the limit key for the current repository.
def _repo_key(project):
    return f"{project.pk}:{project.repo_full_name.lower()}"


# The "check again in N minutes" text.
def _repo_wait_text(project, seconds):
    """The "check again in N minutes" text."""
    minutes = math.ceil(seconds / 60)
    return ngettext(
        "%(repo)s was checked a moment ago. You can check it again in %(count)d minute.",
        "%(repo)s was checked a moment ago. You can check it again in %(count)d minutes.", minutes,
    ) % {"repo": project.repo_full_name, "count": minutes}


# The check result for the current repository name.
def _current_repo_link(project):
    """The check result for the current repository name.

    The check result for the repository saved now. A result for an older name is stale: show nothing."""
    link = getattr(project, "repo_link", None)
    if link is None or not project.repo_full_name or link.repo_full_name.lower() != project.repo_full_name.lower():
        return None
    return link


# Repository check for the "Repo owner" mark.
@owner_project
@require_POST
def repo_check(request, project):
    """Repository check for the "Repo owner" mark."""
    back = redirect("projects:edit", username=project.owner.username, slug=project.slug)
    github_id = github_user_id(request.user)
    if not project.repo_full_name:
        messages.error(request, _("Add a GitHub repository and save the project first."))
    elif github_id is None:
        messages.error(request, _("Sign in with GitHub to check a repository."))
    # After the cheap checks, so they do not use anything up. The cooldown belongs to this project AND this
    # repository: after fixing a typo or linking another repository the owner can check it at once.
    elif wait := claim_cooldown("repo_check", _repo_key(project), REPO_CHECK_COOLDOWN):
        messages.info(request, _repo_wait_text(project, wait))
    elif wait := max(limited_for("repo_check_hour", project.pk, REPO_CHECKS_PER_HOUR, 3600),
                     limited_for("repo_check_user", request.user.pk, REPO_CHECKS_PER_USER_HOUR, 3600)):
        release_cooldown("repo_check", _repo_key(project))  # nothing was checked, so no cooldown either
        minutes = math.ceil(wait / 60)
        messages.info(request, ngettext(
            "That is enough checks for this hour. You can check again in %(count)d minute.",
            "That is enough checks for this hour. You can check again in %(count)d minutes.", minutes,
        ) % {"count": minutes})
    else:
        try:
            result = run_check(project, github_id, actor=request.user)
        except RepoCheckError as exc:
            messages.error(request, exc.message)
        else:
            if result.outcome == AUTHORED and result.link.is_verified:
                messages.success(request, _("Repository checked. You earned Repo owner."))
            elif result.outcome == AUTHORED:
                messages.success(request, _("Repository checked. Repo owner will appear after a short manual review."))
            elif result.outcome == FORK:
                messages.error(request, _("This repository is a fork. Forks cannot earn Repo owner; link the original repository."))
            else:
                messages.error(request, _("This repository is not owned by your personal GitHub account, "
                                          "and its verification file was not found."))
    return back


# ---------- Domain verification ----------

# Data for the domain check block.
def _domain_context(project, row):
    """Data for the domain check block.

    Everything the domain section and its status block need. `row` is None without a usable domain."""
    live = domains.is_live(project)
    return {
        "domain_row": row,
        "domain_live": live,
        "domain_needs_confirm": bool(row and row.status == DomainVerification.Status.VERIFIED and not live),
        "domain_error": domains.error_message(row.last_error) if row else "",
        "domain_shared": domains.error_message("shared_host") if row and domains.is_shared_host(row.domain) else "",
        "domain_dns_host": row.domain_key if row else "",
        "domain_record": domains.record_value(row.token) if row else "",
        "domain_meta": domains.meta_tag(row.token) if row else "",
        "domain_home": domains.homepage_url(project, row.domain) if row else "",
        "domain_token_name": domains.TOKEN_NAME,
    }


# "Check now" for a domain (POST or JSON).
@owner_project
@require_POST
def domain_verify(request, project):
    """The "Check now" button for a domain (POST or JSON).

     "Verify now". Plain POST redirects back; fetch() with Accept: application/json gets JSON."""
    wants_json = "application/json" in request.headers.get("Accept", "")
    row = domains.verification_for(project, create=True)
    method = request.POST.get("method")
    if method not in DomainVerification.Method.values:
        method = DomainVerification.Method.DNS
    scope = f"domain_verify:{method}"
    user_scope = f"{scope}:user"
    user_id = request.user.pk
    ok, status = False, 200
    if not project.live_url:
        message = domains.error_message("no_url")
    elif row is None:
        message = domains.error_message("bad_host")
    elif domains.is_shared_host(row.domain):  # before the rate limit: no request is made for it
        message = domains.error_message("shared_host")
    elif (rate_limit_reached(scope, project.pk, limit=5)
          or rate_limit_reached(user_scope, user_id, limit=30)
          or claim_cooldown("domain_verify_in_flight", user_id, seconds=30)):
        message, status = _("Too many checks. Wait a few minutes, then verify again."), 429
    else:
        was_verified = row.status == DomainVerification.Status.VERIFIED
        try:
            if method == DomainVerification.Method.META:
                is_limited(scope, project.pk, limit=5, window=600)
                is_limited(user_scope, user_id, limit=30, window=3600)
            domains.verify(row, method, actor=request.user)
        except domains.DomainCheckError as exc:
            message = exc.message
            if method == DomainVerification.Method.DNS and exc.code in domains.DNS_FAILURES:
                is_limited(scope, project.pk, limit=5, window=600)
                is_limited(user_scope, user_id, limit=30, window=3600)
        else:
            ok = True
            message = _("Verified. Your domain is confirmed again.") if was_verified else _("Verified. You earned Domain verified.")
        finally:
            release_cooldown("domain_verify_in_flight", user_id)

    if wants_json:
        html = render_to_string("projects/_domain_status.html", {"project": project, **_domain_context(project, row)},
                                request=request)
        return JsonResponse({"ok": ok, "message": message, "html": html}, status=status)
    (messages.success if ok else messages.error)(request, message)
    return redirect(reverse("projects:edit", args=[project.owner.username, project.slug]) + "#domain-title")


# ---------- Publish, delete ----------

# Publish the owner's saved draft.
@owner_project
@require_POST
def publish(request, project):
    if _publish(project):
        messages.success(request, _("Published."))
    return redirect(project)


# Unpublish a project back to a draft.
@owner_project(cleanup=True)
@require_POST
def unpublish(request, project):
    """Unpublish a project back to a draft."""
    if project.status == Project.Status.PUBLISHED:
        project.status = Project.Status.DRAFT
        project.save(update_fields=["status", "updated_at"])
        messages.success(request, _("Moved back to drafts."))
    return redirect("projects:edit", username=project.owner.username, slug=project.slug)


# Deleting a project after confirmation.
@owner_project(cleanup=True)
@require_http_methods(["GET", "POST"])
def delete(request, project):
    """Deleting a project after confirmation.

    GET asks for confirmation, POST deletes."""
    if request.method == "POST":
        project.delete()  # screenshots go with it; signals remove the files
        messages.success(request, _("Project deleted."))
        return redirect("accounts:profile", username=request.user.username)
    return render(request, "projects/delete.html", {"project": project})


# ---------- Screenshots ----------

# Uploading one screenshot separately from the form.
@owner_project
@require_POST
def screenshot_add(request, project):
    """Uploading one screenshot separately from the form.

    Upload without the rest of the form (one file, field "image"). The editor uses the main form."""
    edit_url = redirect(_edit_url(project, "#screenshots"))
    upload = request.FILES.get("image")
    if not upload:
        messages.error(request, _("Choose an image first."))
        return edit_url
    if is_limited("screenshot_add", request.user.pk, limit=20, window=3600):
        messages.error(request, TOO_MANY)
        return edit_url
    try:
        content = clean_screenshot(upload)
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return edit_url
    if not store_screenshots(project, [content]):
        messages.error(request, _("A project can have at most 4 screenshots. Remove one first."))
        return edit_url
    messages.success(request, _("Screenshot added."))
    return edit_url


# Renumber the screenshot order.
def _renumber(project):
    """Renumber the screenshot order."""
    shots = list(project.screenshots.all())
    for index, shot in enumerate(shots):
        shot.order = index
    Screenshot.objects.bulk_update(shots, ["order"])
    return shots


# Delete a screenshot.
@owner_project
@require_POST
def screenshot_delete(request, project, pk):
    """Delete a screenshot."""
    shot = get_object_or_404(project.screenshots, pk=pk)  # only this project's screenshots
    shot.delete()
    _renumber(project)
    messages.success(request, _("Screenshot removed."))
    return redirect(_edit_url(project, "#screenshots"))


# Move a screenshot up or down.
@owner_project
@require_POST
def screenshot_move(request, project, pk):
    """Move a screenshot up or down."""
    shot = get_object_or_404(project.screenshots, pk=pk)
    direction = request.POST.get("direction")
    if direction not in ("up", "down"):
        return HttpResponseBadRequest()
    shots = _renumber(project)
    index = next(i for i, s in enumerate(shots) if s.pk == shot.pk)
    target = index - 1 if direction == "up" else index + 1
    if 0 <= target < len(shots):
        shots[index], shots[target] = shots[target], shots[index]
        for i, s in enumerate(shots):
            s.order = i
        Screenshot.objects.bulk_update(shots, ["order"])
    return redirect(_edit_url(project, "#screenshots"))


# ---------- Build log ----------

# Check whether the client asked for JSON.
def _wants_json(request):
    return "application/json" in request.headers.get("Accept", "")


# Check whether the log already has a launch.
def _has_launch(project):
    return project.log_entries.filter(kind=BuildLogEntry.Kind.LAUNCH).exists()


# Limit of log entries per day.
def _log_limit_reached(project):
    """Limit of log entries per day.

    10 entries a day per project. The DB count survives cache restarts; the cache counter
    also counts entries that were deleted again, so add + delete cannot get around the limit."""
    recent = project.log_entries.filter(created_at__gte=timezone.now() - timedelta(days=1)).count()
    return recent >= LOG_ENTRIES_PER_DAY or is_limited(
        "buildlog_add", project.pk, limit=LOG_ENTRIES_PER_DAY, window=24 * 3600)


# Add a log entry (POST or JSON).
@owner_project
@require_POST
def log_add(request, project):
    """Add a log entry (POST or JSON).

    Plain POST redirects back to the project page; fetch() with Accept: application/json gets JSON."""
    form = BuildLogForm(request.POST, project=project)
    status, entry = 400, None
    if form.is_valid():
        if _log_limit_reached(project):
            form.add_error(None, _("A project can get at most %(n)s build log entries a day. Try again tomorrow.")
                           % {"n": LOG_ENTRIES_PER_DAY})
            status = 429
        else:
            entry = form.save()

    if entry is None:
        if _wants_json(request):
            errors = [str(e) for field_errors in form.errors.values() for e in field_errors]
            return JsonResponse({"ok": False, "message": errors[0]}, status=status)
        # Without JS: show the page again with the errors and the text kept.
        return _render_detail(request, _detail_queryset().get(pk=project.pk), log_form=form, status=status)

    message = _("Posted. Launch date set to today.") if entry.is_launch else _("Posted.")
    if _wants_json(request):
        context = {"entry": entry, "project": project, "is_owner": True}
        return JsonResponse({
            "ok": True,
            "message": message,
            "html": render_to_string("projects/_log_entry.html", context, request=request),
            "launched_html": render_to_string("projects/_launched.html", {"project": project}, request=request),
            "can_launch": not _has_launch(project),
        })
    messages.success(request, message)
    return redirect(project.get_absolute_url() + "#build-log")


# Delete a log entry.
@owner_project
@require_POST
def log_delete(request, project, pk):
    """Delete a log entry.

    Deleting the launch entry keeps launched_at: the project did launch on that date."""
    entry = get_object_or_404(project.log_entries, pk=pk)  # only this project's entries
    if is_limited("buildlog_delete", request.user.pk, limit=60, window=3600):
        if _wants_json(request):
            return JsonResponse({"ok": False, "message": TOO_MANY}, status=429)
        messages.error(request, TOO_MANY)
    else:
        entry.delete()
        if _wants_json(request):
            return JsonResponse({"ok": True, "message": _("Entry deleted."), "can_launch": not _has_launch(project)})
        messages.success(request, _("Entry deleted."))
    return redirect(project.get_absolute_url() + "#build-log")


# ---------- Public page ----------

# Load the data for the project page.
def _detail_queryset():
    return with_uptime(Project.objects.select_related("owner", "repo_link")
                       .prefetch_related("tags", "built_with", "screenshots", "domain_verifications",
                                         "owner__badges", "hallmark_records")
                       .annotate(owner_banned=banned("owner")))


# The project page.
def detail(request, username, slug):
    """The project page."""
    project = get_object_or_404(_detail_queryset(), owner__username__iexact=username, slug=slug)
    is_owner = request.user.is_authenticated and request.user.pk == project.owner_id
    # Drafts, hidden and removed projects, and everything of a suspended or banned user: 404 for everyone
    # but the owner (who sees why a removed project is not public).
    if not is_owner and (project.status != Project.Status.PUBLISHED or project.owner.is_suspended
                         or project.owner_banned):
        raise Http404
    if project.owner.username != username:  # /u/Name/slug/ -> /u/name/slug/
        return redirect(project, permanent=True)
    return _render_detail(request, project)


# Open the saved address of a public project and count the "Visit live" click for the owner's insights.
@require_safe
def visit_live(request, username, slug):
    """302 only to the project's own saved address (never a URL from the request); counts the click (insights)."""
    project = get_object_or_404(published_projects(), owner__username__iexact=username, slug=slug)
    if not project.safe_live_url:
        raise Http404
    track(request, InsightCounter.Kind.LIVE_CLICK, project.owner_id, project.pk)
    response = redirect(project.safe_live_url)
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "no-referrer"
    return response


# Serve the PNG only for a visible project, at an address with a content hash.
@require_safe
def share_image(request, username, slug, digest):
    projects = with_uptime(published_projects().select_related("owner", "repo_link")
                           .prefetch_related("domain_verifications"))
    project = get_object_or_404(projects, owner__username__iexact=username, slug=slug)
    return og.serve_image(og.project_image(project), "project", project.pk, digest)


# Assemble the project page: screenshots, marks, uptime, log.
def _render_detail(request, project, log_form=None, status=200):
    """Assemble the project page: screenshots, marks, uptime, log."""
    is_owner = request.user.is_authenticated and request.user.pk == project.owner_id
    screenshots = list(project.screenshots.all())
    hallmarks = project.hallmarks
    uptime = uptime_summary(project)
    entries = list(project.log_entries.all()[:LOG_SHOWN + 1])  # one extra tells whether there are more
    like_count, liked = like_state(project, request.user)
    public = project.is_published and not project.owner.is_suspended and not project.owner_banned
    related = published_projects().filter(owner_id=project.owner_id).exclude(pk=project.pk)
    from pages import seo
    from pages.templatetags.ui import HALLMARK_LABELS

    mark_labels = [HALLMARK_LABELS[h.kind] for h in hallmarks if h.earned]
    owner_path = reverse("accounts:profile", args=[project.owner.username])
    return render(request, "projects/detail.html", {
        "seo_description": seo.project_description(project, mark_labels),
        "project_ld": seo.json_ld(seo.project_ld(project, project.get_absolute_url(), owner_path, mark_labels))
        if public else "",
        "project": project,
        "person": project.owner,
        "is_owner": is_owner,
        "project_insights": is_owner and can_use(request.user, INSIGHTS_PROJECTS),
        "screenshots": screenshots,
        "hallmarks": hallmarks,
        "dated_marks": dated_marks(project, include_unearned=True),
        "checked": checked_facts(project),
        "commit_share": commit_share(project),
        # Shown while the project is Live, and afterwards as long as there is a check history.
        "uptime": uptime if hallmarks["live"].earned or uptime.last_checked_at else None,
        "steady_checks": STEADY_MIN_CHECKS,
        "case_sections": project.case_sections,
        "tools": list(project.built_with.all()),
        "project_tags": list(project.tags.all()),
        "log_entries": entries[:LOG_SHOWN],
        "log_has_more": len(entries) > LOG_SHOWN,
        "log_form": (log_form or BuildLogForm(project=project)) if is_owner else None,
        "can_launch": is_owner and not _has_launch(project),
        "like_count": like_count,
        "liked": liked,
        "more_projects": project_rows(related, request.user).order_by("-event_at", "-pk")[:3],
        "page_url": absolute_url(project.get_absolute_url()),
        "repo_link": _current_repo_link(project) if is_owner else None,
        # The owner's "Site check" section; None (nothing shown) while SITE_CHECKS_ENABLED is off.
        "site_check": site_check.panel(request.user, project) if is_owner and site_check_flags.enabled() else None,
        "public_project": public,
        "share_image_url": og.image_url("projects:share_image", og.project_image(project),
                                       project.owner.username, project.slug) if public else "",
        # The badge panel is for the author, and only once there is a public page to link to.
        "embed": embed_snippets(project.owner, project) if is_owner and public else None,
    }, status=status)
