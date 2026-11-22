"""Spam protection for the support form without outside services.

Spam protection for /support/ without outside services.

- Honeypot: a field people never see. A filled one is a bot; it gets the "sent" page and nothing is stored.
- Fill-time token: the form carries a signed timestamp; a POST less than 3 seconds after the page was made, or
  with a broken or old token, is refused.
- Rate limits: 3 messages an hour and 10 a day per session, per signed-in account and per salted hash of the
  IP address. The hash lives only in the cache (database-backed in production), never in message rows or logs.
  It expires with the window; daily prune_support physically removes expired database cache rows.
- Duplicates: the same address and text within 24 hours count as one message.
"""
import hashlib
import hmac
import ipaddress
import re
import time

from django.conf import settings
from django.core import signing
from django.core.cache import cache

MIN_FILL_SECONDS = 3
TOKEN_MAX_AGE = 2 * 60 * 60
TOKEN_SALT = "support.form.started"
LIMITS = (("hour", 3, 60 * 60), ("day", 10, 24 * 60 * 60))
DUPLICATE_WINDOW = 24 * 60 * 60


# ---------- Fill-time token ----------

def issue_token(now=None):
    """A signed time of when the form was shown."""
    return signing.dumps({"t": round(now if now is not None else time.time(), 3)}, salt=TOKEN_SALT)


def token_problem(token, now=None):
    """Whether the form was filled in like a person would: '', 'fast' or 'expired'.

    '' when the form was filled in a human way, else 'fast' or 'expired' (a broken token counts as expired)."""
    try:
        started = signing.loads(token or "", salt=TOKEN_SALT, max_age=TOKEN_MAX_AGE)["t"]
    except (signing.BadSignature, KeyError, TypeError):
        return "expired"
    elapsed = (now if now is not None else time.time()) - float(started)
    return "fast" if elapsed < MIN_FILL_SECONDS else ""


# ---------- Rate limits ----------

def _is_ip(value):
    """Whether the text is a real IPv4/IPv6 address (and not junk from a header)."""
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def client_ip(request):
    """The visitor's address from the trusted proxy or REMOTE_ADDR (only for the salted limit hash).

    The visitor's address as the trusted proxy reports it (settings.CLIENT_IP_HEADER), else REMOTE_ADDR.

    X-Forwarded-For is a list: every proxy APPENDS the address it saw, so the left part is whatever the client
    sent (anyone can fake it) and only the last TRUSTED_PROXY_COUNT entries were written by our own proxies. With
    N trusted proxies the client is the N-th entry from the right; Heroku's router is one proxy, so N = 1 takes the
    rightmost entry. A chain shorter than N, or a value that is not an IP address, means the request did not come
    through the proxies we trust: then REMOTE_ADDR is used. Without CLIENT_IP_HEADER no header is trusted at all.
    The address is never stored: callers only hash it into a cache key (ip_key, accounts.people.visitor_key)."""
    remote = (request.META.get("REMOTE_ADDR") or "").strip()
    header = getattr(settings, "CLIENT_IP_HEADER", "") or "REMOTE_ADDR"
    if header == "REMOTE_ADDR":
        return remote
    value = request.META.get(header) or ""
    if header == "HTTP_X_FORWARDED_FOR":
        parts = [part.strip() for part in value.split(",")]
        trusted = max(1, int(getattr(settings, "TRUSTED_PROXY_COUNT", 1)))
        if len(parts) < trusted:
            return remote
        candidate = parts[-trusted]
    else:
        candidate = value.split(",")[0].strip()  # single-value headers set by the proxy (X-Real-IP)
    return candidate if _is_ip(candidate) else remote


def ip_key(ip):
    """A salted hash of the address (only a cache key).

    A salted one-way hash of the address. Used only as a cache key; the address itself is never kept."""
    return hmac.new(settings.SECRET_KEY.encode(), f"support-ip:{ip}".encode(), hashlib.sha256).hexdigest()[:32]


def client_keys(request):
    """Who is sending: session, account, address hash.

    Who is sending: the session, the account (when signed in) and the hashed address."""
    if not request.session.session_key:
        request.session.save()  # a session cookie only after a POST to this form (strictly necessary)
    keys = [f"s:{request.session.session_key}", f"ip:{ip_key(client_ip(request))}"]
    if request.user.is_authenticated:
        keys.append(f"u:{request.user.pk}")
    return keys


def _count_key(window, key):
    """Cache key of the counter for a window and a sender."""
    return f"support:rl:{window}:{key}"


def is_limited(keys):
    """Whether any key has already sent the maximum for the hour or the day.

    True when any key already sent the most messages allowed in an hour or a day. Counts nothing."""
    return any((cache.get(_count_key(window, key)) or 0) >= limit for key in keys for window, limit, _s in LIMITS)


def count(keys):
    """Count one accepted message for each key.

    Counts one accepted message for every key."""
    for key in keys:
        for window, _limit, seconds in LIMITS:
            cache_key = _count_key(window, key)
            cache.add(cache_key, 0, timeout=seconds)  # the window starts with the first message
            try:
                cache.incr(cache_key)
            except ValueError:  # expired between add() and incr()
                cache.set(cache_key, 1, timeout=seconds)


# ---------- Duplicates ----------

def _normalized(text):
    """Text without extra spaces or letter case (for finding duplicates)."""
    return re.sub(r"\s+", " ", text or "").strip().lower()


def claim_first(email, body):
    """Whether this is the first copy of the text from this address today.

    True for the first copy of this text from this address within 24 hours (cache.add is atomic)."""
    digest = hashlib.sha256(f"{email.strip().lower()}\n{_normalized(body)}".encode()).hexdigest()
    return cache.add(f"support:dup:{digest}", 1, timeout=DUPLICATE_WINDOW)
