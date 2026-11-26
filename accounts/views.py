"""Account pages: sign-in, sign-out, settings, terms, export, deletion, profile."""
import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.utils import timezone, translation
from django.urls import reverse
from django.utils.encoding import iri_to_uri
from django.utils.html import strip_tags
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _, ngettext
from django.views.decorators.http import require_GET, require_http_methods

from community import flags as community_flags
from insights import stats as insight_stats
from insights.models import InsightCounter
from insights.track import track
from config.ratelimit import is_limited
from accounts.features import (BADGE_STYLES, PORTFOLIO_PDF, PRO_BADGE, PROFILE_ACCENTS, can_use, pinned_limit,
                               pro_features_offered)
from billing import flags as billing_flags
from accounts.roles import can_write
from moderation.visibility import visible_users
from projects.badges import embed_snippets
from projects.rendering import render_user_markdown
from social.queries import is_following

from config import branding
from config.site import absolute_url
from pages import og

from .contact import public_contact
from .deletion import delete_account
from .export import build_export
from .forms import POPULAR_SKILLS, SETTINGS_SECTIONS, AcceptTermsForm, DeleteAccountForm, SettingsForm
from .models import User
from .links import safe_links
from .shipweek import last_weeks, shipped_weeks, streak
from .profile import (TABS, completion_steps, dated_marks, proof_wall, profile_built_with, profile_drafts, profile_log, profile_pinned, profile_projects,
                      profile_stats)


# Allow a return only to an address on this site.
def _safe_next(request):
    target = request.POST.get("next") or request.GET.get("next") or ""
    ok = url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure())
    return target if ok else ""


# Sign-in page with the GitHub button.
def login_page(request):
    """Sign-in page with the GitHub button.

    Sign-in page. The button POSTs to allauth's GitHub login (CSRF-protected)."""
    if request.user.is_authenticated:
        return redirect(settings.LOGIN_REDIRECT_URL)
    return render(request, "accounts/login.html", {
        "next": _safe_next(request),
        "configured": settings.GITHUB_OAUTH_CONFIGURED,
    })


# GET asks "Sign out?", POST signs out.
@require_http_methods(["GET", "POST"])
def logout_page(request):
    """GET asks "Sign out?", POST signs out.

    GET asks "Sign out?", POST signs out. A plain link must never log anyone out."""
    if not request.user.is_authenticated:
        return redirect(settings.LOGOUT_REDIRECT_URL)
    if request.method == "POST":
        logout(request)
        messages.success(request, _("You are signed out."))
        return redirect(settings.LOGOUT_REDIRECT_URL)
    return render(request, "accounts/logout.html")


# Settings of the current user.
@login_required
@require_http_methods(["GET", "POST"])
def settings_page(request):
    """Settings of the current user.

    Edit your own settings. There is no user id in the URL, so only request.user can be edited."""
    user = request.user
    editable = can_write(user)
    requested = request.POST.get("section", request.GET.get("section"))
    section = requested if requested in SETTINGS_SECTIONS else "profile"
    settings_url = reverse("accounts:settings")
    if request.method == "POST":
        if user.is_suspended:
            return HttpResponseForbidden(_("Your account is suspended."))
        if (requested is not None and requested not in SETTINGS_SECTIONS) or section == "share":
            raise Http404
        form = SettingsForm(request.POST, request.FILES, instance=user, can_edit_profile=editable,
                            section=section if requested else None)
        if is_limited("settings", user.pk, limit=30, window=600):
            form.add_error(None, _("Too many changes in a short time. Try again in a few minutes."))
        elif form.is_valid():
            user = form.save()
            with translation.override(user.preferred_language or translation.get_language()):
                messages.success(request, _("Saved"))
            return redirect(settings_url if section == "profile" else f"{settings_url}?section={section}")
        if not requested:
            section = "all"
    else:
        form = SettingsForm(instance=user, can_edit_profile=editable, section=section)
    pro_embeds, styles_locked = [], False
    if section == "share" and pro_features_offered():
        if can_use(user, BADGE_STYLES):
            labels = {"compact": _("Compact badge"), "dark": _("Dark badge"), "streak": _("Streak badge")}
            pro_embeds = [(style, labels[style], embed_snippets(user, style=style)) for style in labels]
        else:
            styles_locked = True
    return render(request, "accounts/settings.html", {
        "form": form, "can_edit_profile": editable, "section": section, "sections": SETTINGS_SECTIONS,
        "pro_embeds": pro_embeds, "styles_locked": styles_locked,
        "popular_skills": POPULAR_SKILLS, "embed": embed_snippets(user, style="builder") if section == "share" else None,
        "classic_embed": embed_snippets(user) if section == "share" else None,
        "profile_url": absolute_url(reverse("accounts:profile", args=[user.username])),
    })


# Agreement to a new terms version.
@login_required
@require_http_methods(["GET", "POST"])
def accept_terms(request):
    """Agreement to a new terms version.

    Asked after settings.TERMS_VERSION changes (see config.middleware.TermsAcceptanceMiddleware)."""
    user = request.user
    target = _safe_next(request) or settings.LOGIN_REDIRECT_URL
    if user.terms_version_accepted == settings.TERMS_VERSION:
        return redirect(target)
    form = AcceptTermsForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save(user)
        messages.success(request, _("Thank you. You accepted the updated Terms."))
        return redirect(target)
    return render(request, "accounts/accept_terms.html", {"form": form, "next": _safe_next(request)})


# Return JSON with the user's data (POST only).
@login_required
@require_http_methods(["POST"])
def export_data(request):
    """Return JSON with the user's data (POST only).

    JSON file with the signed-in user's data. POST, so a link preview or prefetch never triggers it."""
    user = request.user
    if is_limited("export", user.pk, limit=10, window=3600):
        messages.error(request, _("Too many downloads in a short time. Try again later."))
        return redirect("accounts:settings")
    data = build_export(user, absolute=absolute_url)
    filename = f"{branding.SITE_NAME.lower()}-{user.username}-{timezone.now():%Y-%m-%d}.json"
    response = HttpResponse(
        json.dumps(data, ensure_ascii=False, indent=2), content_type="application/json; charset=utf-8",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "no-store"
    return response


# Explanation and confirmation of account deletion.
@login_required
@require_http_methods(["GET", "POST"])
def delete_account_page(request):
    """Explanation and confirmation of account deletion.

    Explains what happens, then deletes after the user types their username.

    Allowed for suspended users too: deleting your data is a right, not a write to the site.
    """
    user = request.user
    form = DeleteAccountForm(request.POST or None, user=user)
    if request.method == "POST":
        if is_limited("account_delete", user.pk, limit=10, window=3600):
            form.add_error(None, _("Too many attempts. Try again later."))
        elif form.is_valid():
            from billing.providers.base import ProviderError

            try:
                delete_account(user)
            except ProviderError:
                if billing_flags.enabled():
                    form.add_error(None, _("Your subscription could not be cancelled at the payment provider, so nothing "
                                           "was deleted. Try again in a few minutes or write to support."))
                else:
                    form.add_error(None, _("Something went wrong. Reload the page and try again."))
            else:
                logout(request)
                messages.success(request, _("Your account and everything in it were deleted."))
                return redirect("pages:landing")
    return render(request, "accounts/delete_account.html", {"form": form, "community_enabled": community_flags.enabled()})


# Public profile; unknown and suspended accounts give the same 404.
def profile(request, username):
    """Public profile; unknown and suspended accounts give the same 404.

    Public profile. Unknown and suspended users give the same 404: no hint that the account exists.
    The system account (the official author of news and notices) has no profile page for anyone, also not for
    superusers: it is edited in the admin."""
    person = public_person(username)
    if person.username != username:
        return redirect("accounts:profile", username=person.username, permanent=True)
    is_me = request.user.pk == person.pk
    tab = request.GET.get("tab")
    tab = tab if tab in TABS else "projects"
    projects = profile_projects(person, history=tab == "proof", card_user=request.user if tab == "projects" else None)
    pinned = profile_pinned(person, projects, limit=pinned_limit(person)) if tab == "projects" else []
    pinned_ids = {p.pk for p in pinned}
    now = timezone.now()
    weeks = shipped_weeks(person.pk)
    stats = profile_stats(person, projects)
    about_html = render_user_markdown(person.about) if person.about and (tab == "about" or not person.headline) else ""
    about_excerpt = " ".join(strip_tags(about_html).split())[:160]
    description = ngettext("%(count)s verified project", "%(count)s verified projects", stats["verified"])
    description %= {"count": stats["verified"]}
    context = {
        "person": person,
        "is_me": is_me,
        "tab": tab,
        "links": safe_links(person),
        "stats": stats,
        "projects": projects,
        "other_projects": [p for p in projects if p.pk not in pinned_ids],
        "pinned": pinned,
        "contact": public_contact(person),
        "profile_url_absolute": absolute_url(reverse("accounts:profile", args=[person.username])),
        "share_image_url": og.image_url("accounts:share_image", og.profile_image(person, projects), person.username),
        "description": " · ".join(filter(None, (person.headline or about_excerpt, person.get_status_display(), description))),
        "following": is_following(request.user, person),
        "drafts": profile_drafts(person, request.user) if is_me and tab == "projects" else [],
        "shipping_streak": streak(weeks, now),
        "ship_weeks": last_weeks(weeks, now),
        "has_shipped": bool(weeks),
        # Pro (accounts.features): the accent and the badge are shown only while the person has Pro; the saved choice
        # stays, so both come back with Pro.
        "accent": person.profile_accent if person.profile_accent and can_use(person, PROFILE_ACCENTS) else "",
        "pro_badge": person.show_pro_badge and can_use(person, PRO_BADGE),
    }
    if is_me:
        context["insight_widget"] = insight_stats.week_widget(person, now)
    if is_me and not person.completion_dismissed and can_write(request.user):
        steps = completion_steps(person, projects)
        finished = sum(done for _, done, _ in steps)
        if finished < len(steps):
            context.update(completion=steps, completed=finished)
    if tab == "proof":
        context["proof_groups"] = proof_wall(projects)
    elif tab == "log":
        context["log_entries"] = profile_log(person)
    elif tab == "about":
        context["about_html"] = about_html
        context["skills"] = list(person.skills.all())
        context["built_with"] = profile_built_with(person)
    return render(request, "accounts/profile.html", context)


# Return a profile that may be shown publicly.
def public_person(username):
    try:
        return visible_users(User.objects.filter(is_system_account=False)).get(username__iexact=username)
    except User.DoesNotExist as exc:
        raise Http404 from exc


# Serve the PNG for a public profile and its valid stamps.
@require_http_methods(["GET", "HEAD"])
def share_image(request, username, digest):
    person = public_person(username)
    return og.serve_image(og.profile_image(person, profile_projects(person)), "profile", person.pk, digest)


# Open only the saved contact address of a visible profile and count the "Contact" click (mailto too).
@require_http_methods(["GET", "HEAD"])
def contact_redirect(request, username):
    """302 to the saved, validated contact address (http(s) or mailto). One server-side path for both kinds counts
    the click without JS; HEAD, prefetch and bots are not counted (insights/track.py)."""
    person = public_person(username)
    url = public_contact(person)
    if not url:
        raise Http404
    track(request, InsightCounter.Kind.CONTACT_CLICK, person.pk)
    response = HttpResponse(status=302, headers={"Location": iri_to_uri(url), "Cache-Control": "no-store",
                                                 "Referrer-Policy": "no-referrer"})
    return response


# Hide the completion hints, for the account owner only.
@login_required
@require_http_methods(["POST"])
def dismiss_completion(request):
    if not can_write(request.user):
        return HttpResponseForbidden()
    User.objects.filter(pk=request.user.pk).update(completion_dismissed=True)
    return redirect("accounts:profile", username=request.user.username)


# Printable portfolio page (Pro tool): owner only; without access an offer; 404 while Pro tools are not offered.
@login_required
@require_GET
def portfolio(request):
    """A print view built from the signed-in member's public profile and projects."""
    if not pro_features_offered():
        raise Http404
    person = public_person(request.user.username)
    from projects.proof import commit_share

    allowed = can_use(person, PORTFOLIO_PDF)
    context = {"person": person, "allowed": allowed}
    if allowed:
        projects = profile_projects(person, history=True)
        weeks = shipped_weeks(person.pk)
        context.update({
            "rows": [{"project": p, "marks": dated_marks(p), "share": commit_share(p)} for p in projects],
            "stats": profile_stats(person, projects),
            "shipping_streak": streak(weeks, timezone.now()),
            "contact": public_contact(person),
            "links": safe_links(person),
            "profile_url_absolute": absolute_url(reverse("accounts:profile", args=[person.username])),
            "generated": timezone.now(),
        })
    response = render(request, "accounts/portfolio.html", context)
    response["Cache-Control"] = "private, no-store"
    return response
