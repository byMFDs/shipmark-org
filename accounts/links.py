"""Profile links: what we accept and how we show them.

Profile links: what is accepted, and how a link is shown.

Only http(s) links without a password in them. X, LinkedIn and Telegram must point to their own site.
The linked GitHub account is added automatically. Other GitHub addresses get their icon from the domain.
"""
from urllib.parse import unquote, urlsplit

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from .models import ProfileLink

MAX_LINKS = 6
HOSTS = {
    ProfileLink.Kind.X: ("x.com", "twitter.com"),
    ProfileLink.Kind.LINKEDIN: ("linkedin.com",),
    ProfileLink.Kind.TELEGRAM: ("t.me", "telegram.me", "telegram.dog"),
}
ICONS = {  # static/icons/<name>.svg
    ProfileLink.Kind.WEBSITE: "globe",
    "github.com": "github",
    ProfileLink.Kind.X: "x",
    ProfileLink.Kind.LINKEDIN: "linkedin",
    ProfileLink.Kind.TELEGRAM: "telegram",
    ProfileLink.Kind.OTHER: "link",
}


# Whether a host is one of the allowed domains or a subdomain of one.
def _host_matches(host, allowed):
    return any(host == name or host.endswith("." + name) for name in allowed)


# Read old addresses with or without a scheme and skip addresses that cannot be parsed.
def _split_url(url):
    url = (url or "").strip()
    if "://" not in url and not url.startswith("//"):
        url = f"//{url}"
    try:
        return urlsplit(url)
    except ValueError:
        return None


# Use one spelling for www and bare domains.
def _host(parts):
    return (parts.hostname or "").rstrip(".").removeprefix("www.")


# Match the GitHub profile already supplied by the user's sign-in.
def _is_own_github(parts, github_login):
    return bool(github_login and _host(parts) == "github.com"
                and unquote(parts.path).strip("/").casefold() == github_login.casefold())


# Refuse ambiguous addresses that browsers may open on a different host.
def _is_public_address(parts, url):
    return (parts is not None and parts.scheme in ("http", "https") and "." in _host(parts)
            and parts.username is None and parts.password is None
            and "\\" not in url and not any(ord(ch) <= 32 or ord(ch) == 127 for ch in url))


# Check the saved address and stop users from duplicating the automatic link.
def clean_link(kind, url, github_login=""):
    """Check and normalise a link of a given type.

    Returns the cleaned URL or raises ValidationError."""
    url = (url or "").strip()
    parts = _split_url(url)
    if not _is_public_address(parts, url):
        raise ValidationError(_("Enter a public web address that starts with http:// or https://."), code="invalid")
    if _is_own_github(parts, github_login):
        raise ValidationError(_("Your GitHub profile is already linked automatically."), code="own_github")
    allowed = HOSTS.get(kind)
    if allowed and not _host_matches(_host(parts), allowed):
        raise ValidationError(
            _("This does not look like a %(kind)s address. Use the kind “Other” for any other site."),
            code="wrong_host", params={"kind": ProfileLink.Kind(kind).label},
        )
    if len(url) > 200:
        raise ValidationError(_("The address is too long (200 characters at most)."), code="too_long")
    return url


# Leave the automatic GitHub link as the only public copy of the linked profile.
def safe_links(user):
    """Only the saved links that are still valid (http/https).

    The user's links, only those that are still valid http(s) (whatever is stored). For display."""
    out = []
    for link in user.links.all():
        parts = _split_url(link.url)
        if _is_public_address(parts, link.url) and not _is_own_github(parts, user.github_login):
            out.append(link)
    return out


# Pick GitHub's icon only for links that really go to github.com.
def profile_link_icon(kind, url):
    parts = _split_url(url)
    if _is_public_address(parts, url) and _host(parts) == "github.com":
        return ICONS["github.com"]
    return ICONS.get(kind, "link")


# Show the handle or a short domain and path while the full address stays clickable.
def display_url(url, kind=None):
    parts = _split_url(url)
    if not parts or not _host(parts):
        return ""
    host = _host(parts)
    path = [segment for segment in parts.path.split("/") if segment]
    if path:
        if host == "github.com":
            return path[-1]
        if kind in (ProfileLink.Kind.X, ProfileLink.Kind.TELEGRAM) and _host_matches(host, HOSTS[kind]):
            return "@" + path[0].lstrip("@")
        if kind == ProfileLink.Kind.LINKEDIN and _host_matches(host, HOSTS[kind]) and path[0] == "in" and len(path) > 1:
            return path[1]
    if "xn--" in host:
        try:
            host = host.encode("ascii").decode("idna")
        except UnicodeError:
            pass
    suffix = "/" + "/".join(path) if path else ""
    return host + suffix if len(host) + len(suffix) <= 40 else host
