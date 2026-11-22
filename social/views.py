"""The feed and the "follow" and "like" buttons."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from accounts.roles import can_write
from accounts.shipweek import shipped_this_week
from config.ratelimit import is_limited
from insights import stats as insight_stats
from news.views import news_author
from moderation.pages import write_blocked_message
from moderation.visibility import visible_users
from projects.models import Project

from . import feed as feeds
from . import queries
from .models import Follow, Like

User = get_user_model()

# Per signed-in user. Generous for a person, tight for a script.
FOLLOW_LIMIT = (60, 3600)
LIKE_LIMIT = (120, 3600)


# Whether the client expects JSON (fetch from JS) rather than a normal page.
def _wants_json(request):
    return "application/json" in request.headers.get("Accept", "")


# Where to return after a normal POST (only addresses on this site).
def _safe_next(request, default):
    """Where to return after a normal POST (only addresses on this site).

    Where a plain POST goes back to. Only addresses on this site are accepted."""
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return default


# Refusal: JSON for fetch, or a message and a redirect.
def _fail(request, message, status, back):
    """Refusal: JSON for fetch, or a message and a redirect."""
    if _wants_json(request):
        return JsonResponse({"ok": False, "message": message}, status=status)
    messages.error(request, message)
    return redirect(back)


# Success: JSON for fetch, or a message and a redirect.
def _done(request, data, message, back):
    """Success: JSON for fetch, or a message and a redirect."""
    if _wants_json(request):
        return JsonResponse({"ok": True, **data})
    messages.success(request, message)
    return redirect(back)


# Decorator: POST only, sign-in, the right to post, a rate limit.
def social_action(name, limit, window):
    """Decorator: POST only, sign-in, the right to post, a rate limit.

    POST only; signed in; not suspended; rate limited. Checked before the target is even looked up."""
    # Wrap the view with checks (the decorator itself takes parameters).
    def decorator(view):
        # Checks before the action: POST, sign-in, the right to post, the limit.
        @wraps(view)
        @require_POST
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                if _wants_json(request):
                    return JsonResponse({"ok": False, "message": _("Sign in to do this.")}, status=401)
                return redirect_to_login(_safe_next(request, "/"))
            back = _safe_next(request, "/")
            if not can_write(request.user):
                return _fail(request, write_blocked_message(request.user), 403, back)
            if is_limited(name, request.user.pk, limit=limit, window=window):
                return _fail(request, _("Too many changes in a short time. Try again in a few minutes."), 429, back)
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


# ---------- Follow ----------

# A visible person by name, or 404.
def _person(username):
    # Suspended and banned users look the same as missing ones; the system account cannot be followed.
    return get_object_or_404(visible_users(User.objects.filter(is_system_account=False)), username__iexact=username)


# Follow or unfollow.
def _follow_change(request, username, follow):
    """Follow or unfollow."""
    person = _person(username)
    back = _safe_next(request, reverse("accounts:profile", args=[person.username]))
    if person.pk == request.user.pk:
        return _fail(request, _("You cannot follow yourself."), 400, back)
    if follow:
        Follow.objects.get_or_create(follower=request.user, following=person)  # idempotent; the unique pair also guards races
        message = _("Following @%(username)s.") % {"username": person.username}
    else:
        Follow.objects.filter(follower=request.user, following=person).delete()
        message = _("Unfollowed @%(username)s.") % {"username": person.username}
    return _done(request, {"pressed": follow, "count": queries.follower_count(person)}, message, back)


# Follow a person (POST).
@social_action("follow", *FOLLOW_LIMIT)
def follow(request, username):
    return _follow_change(request, username, True)


# Stop following (POST).
@social_action("follow", *FOLLOW_LIMIT)
def unfollow(request, username):
    return _follow_change(request, username, False)


# ---------- Like ----------

# A project that can be liked, or 404.
def _likeable(username, slug):
    """A project that can be liked, or 404.

    Published and not suspended: anything else is a 404, drafts of other people included."""
    return get_object_or_404(
        queries.published_projects().select_related("owner"), owner__username__iexact=username, slug=slug,
    )


# Like or unlike.
def _like_change(request, username, slug, like):
    """Like or unlike."""
    project = _likeable(username, slug)
    back = _safe_next(request, project.get_absolute_url())
    # Decision: no likes on your own project. A like is a signal from someone else, and
    # self-likes would only pad the number.
    if project.owner_id == request.user.pk:
        return _fail(request, _("You cannot like your own project."), 400, back)
    if like:
        Like.objects.get_or_create(user=request.user, project=project)
        message = _("Liked.")
    else:
        Like.objects.filter(user=request.user, project=project).delete()
        message = _("Like removed.")
    count, _liked = queries.like_state(project, request.user)
    return _done(request, {"pressed": like, "count": count}, message, back)


# Like a project (POST).
@social_action("like", *LIKE_LIMIT)
def like(request, username, slug):
    return _like_change(request, username, slug, True)


# Remove a like (POST).
@social_action("like", *LIKE_LIMIT)
def unlike(request, username, slug):
    return _like_change(request, username, slug, False)


# ---------- Feed ----------

# A new person's first steps: the first project and the profile; an empty list when everything is done.
def next_steps(user):
    """A new person's first steps: the first project and the profile; an empty list when everything is done.

    The first steps of a new member, shown on top of For You so the first page after sign-up is never a dead end:
    "Add your first project" while the person has no project at all (a draft counts: it is started), and
    "Complete your profile" while the profile has neither a headline nor an about text. One query (the project
    check); the profile fields are on the user row. Full profile onboarding is upgrade part 4."""
    if not user.is_authenticated:
        return []
    steps = []
    if not Project.objects.filter(owner=user).exists():
        steps.append("project")
    if not (user.headline or user.about):
        steps.append("profile")
    return steps


# The feed page with tabs, filters and "Show more".
@require_GET
def feed(request):
    """The feed page with tabs, filters and "Show more".

    /feed/: tabs For you (default), Following, News; filters in the URL (social/feed.py); "Load more" as JSON."""
    user = request.user
    params = feeds.FeedForm(request.GET).values(user)
    tab, page = params["tab"], params["page"]
    if page > queries.MAX_PAGE:
        raise Http404
    now = timezone.now()
    if tab == "news":
        items, has_next = feeds.news_items(page)
    elif tab == "following":
        items, has_next = queries.following_feed(user, page)
    else:
        items, has_next = feeds.for_you(user, params, now)
    next_url = feeds.feed_url(params, page=page + 1) if has_next else ""
    author = news_author() if tab == "news" else None

    if _wants_json(request):  # "Load more"
        return JsonResponse({
            "html": render_to_string("social/_items.html", {"items": items, "news_author": author}, request=request),
            "next_url": next_url,
        })
    base = {**params, "page": 1}
    week, shipped = shipped_this_week(user, now) if tab == "foryou" and page == 1 else (None, [])
    return render(request, "social/feed.html", {
        "tab": tab, "params": params, "items": items, "page": page, "news_author": author,
        "next_url": next_url,
        "prev_url": feeds.feed_url(params, page=page - 1) if page > 1 else "",
        "foryou_url": feeds.feed_url({**base, "tab": "foryou"}),
        "following_url": feeds.feed_url({**base, "tab": "following"}),
        "news_url": feeds.feed_url({**base, "tab": "news"}),
        "clear_url": feeds.feed_url({**base, "tag": "", "tool": "", "mark": "", "range": "all", "sort": "popular"}),
        "has_filters": feeds.has_filters(params),
        "filter_count": sum(bool(params[key]) for key in ("tag", "tool", "mark"))
                        + (params["range"] != "all") + (params["sort"] != "popular"),
        "ship_week": week,
        "shipped": shipped,
        "ranges": feeds.RANGES, "sorts": feeds.SORTS, "marks": feeds.MARKS,
        "tags": feeds.tag_options(params["tag"]) if tab == "foryou" else [],
        "tools": feeds.tool_options() if tab == "foryou" else [],
        "latest_news": feeds.latest_news() if tab != "news" else [],
        "next_steps": next_steps(user) if tab == "foryou" and page == 1 else [],
        # Owner insights in the right column: this week's profile views (one query, signed-in, first page only).
        "insight_widget": (insight_stats.week_widget(user, now)
                           if user.is_authenticated and tab == "foryou" and page == 1 else None),
    })
