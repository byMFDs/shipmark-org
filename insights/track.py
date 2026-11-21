"""Підрахунок подій для owner insights: хто не рахується, дедуплікація на добу в кеші, атомарне збільшення.

Privacy rules (owner insights):
- The database gets only +1 on an aggregated counter (insights/models.py).
- One person counts once a day per event and object. The check is a salted HMAC kept in the cache only, until the
  end of the UTC day. The salt is derived from SECRET_KEY and the date, so it changes every day and yesterday's keys
  cannot be linked to today's. Signed-in visitors are keyed by their account id, others by address + user agent;
  neither the address, the user agent nor the hash is written anywhere else (no model, no log line).
- Not counted: the owner, staff, bots and crawlers (user agent patterns, an empty user agent), HEAD requests and
  prefetch / prerender / preview requests (Purpose, Sec-Purpose, X-Purpose, X-Moz headers). Callers check that
  the profile or project is public.
A failure here is logged and swallowed: a counter must never break a page or a redirect.
"""
import hashlib
import hmac
import logging
import re
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from support.antispam import client_ip

from .models import InsightCounter

logger = logging.getLogger(__name__)

Kind = InsightCounter.Kind

# Crawlers, link previews, uptime monitors, scripts and headless browsers. A real browser's user agent contains none
# of these words. Matched only, never stored.
BOT_PATTERN = re.compile(
    r"bot\b|bot/|crawl|spider|slurp|scrap|preview|fetcher|monitor|uptime|pingdom|lighthouse|headless|phantom|"
    r"selenium|puppeteer|playwright|curl|wget|python|httpx|aiohttp|go-http|java/|okhttp|axios|node-fetch|libwww|"
    r"facebookexternalhit|facebookcatalog|embedly|whatsapp|telegram|discord|slack|linkedin|skype|vkshare|"
    r"pinterest|redditbot|bitly|tumblr|outbrain|quora|ahrefs|semrush|mj12|dotbot|yandex|baidu|duckduck|petal|"
    r"bytespider|gptbot|chatgpt|oai-search|claude|anthropic|perplexity|ccbot|cohere|amazonbot|applebot|"
    r"google-inspectiontool|googleother|mediapartners|adsbot|feedfetcher|bingpreview|validator|checker",
    re.IGNORECASE,
)
# Headers that browsers and proxies send for speculative loads (link prefetch, prerender, link previews).
PURPOSE_HEADERS = ("HTTP_PURPOSE", "HTTP_SEC_PURPOSE", "HTTP_X_PURPOSE", "HTTP_X_MOZ")
SPECULATIVE = ("prefetch", "prerender", "preview")


# Чи запит зроблено не людиною: бот за user agent, HEAD або попереднє завантаження.
def is_automated(request):
    """True for anything that is not a person opening the page: HEAD, bots, empty user agent, prefetch."""
    if request.method not in ("GET", "POST"):
        return True
    agent = request.META.get("HTTP_USER_AGENT", "")
    if not agent.strip() or BOT_PATTERN.search(agent):
        return True
    for header in PURPOSE_HEADERS:
        value = request.META.get(header, "").lower()
        if any(word in value for word in SPECULATIVE):
            return True
    return False


# Чи рахувати цей запит для власника owner_id: не сам власник, не staff, не бот.
def counts_for(request, owner_id):
    """True when this request may count for the profile or project of `owner_id`."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and (user.pk == owner_id or user.is_staff):
        return False
    return not is_automated(request)


# Понеділок ISO-тижня для дати.
def week_start(day):
    """Monday of the ISO week that holds `day`."""
    return day - timedelta(days=day.weekday())


# Сіль доби: похідна від SECRET_KEY і дати, щодня інша.
def _day_salt(day):
    return hmac.new(settings.SECRET_KEY.encode(), f"insights-salt:{day.isoformat()}".encode(), hashlib.sha256).digest()


# Скільки секунд лишилось до кінця доби UTC (термін життя запису в кеші).
def _seconds_to_midnight(now):
    end = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=now.tzinfo)
    return max(1, int((end - now).total_seconds()))


# Хто дивиться: id акаунта або адреса + user agent; лише як вхід для хешу, ніде не зберігається.
def _visitor(request):
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return f"user:{user.pk}"
    return f"anon:{client_ip(request)}|{request.META.get('HTTP_USER_AGENT', '')}"


# True лише для першої такої події цієї людини з цим об'єктом сьогодні (запис у кеші до кінця доби).
def first_today(request, kind, target, now=None):
    """True the first time today this visitor causes `kind` on `target` ("u<id>" or "p<id>").

    Only a salted hash goes to the cache, with an expiry at the end of the UTC day."""
    now = now or timezone.now()
    digest = hmac.new(_day_salt(now.date()), f"{_visitor(request)}|{kind}|{target}".encode(),
                      hashlib.sha256).hexdigest()[:40]
    return cache.add(f"insights:seen:{digest}", 1, timeout=_seconds_to_midnight(now))


# Атомарно додає 1 до лічильника тижня; правильно і при одночасних запитах (SQLite і PostgreSQL).
def add(kind, owner_id, project_id=None, day=None):
    """+1 on the counter of this week. UPDATE ... SET count = count + 1 first; when no row exists, INSERT; when two
    requests insert at once, the unique constraint refuses the second one and it falls back to the UPDATE."""
    week = week_start(day or timezone.now().date())
    rows = InsightCounter.objects.filter(kind=kind, owner_id=owner_id, project_id=project_id, week_start=week)
    if rows.update(count=F("count") + 1):
        return
    try:
        with transaction.atomic():
            InsightCounter.objects.create(kind=kind, owner_id=owner_id, project_id=project_id, week_start=week, count=1)
    except IntegrityError:
        rows.update(count=F("count") + 1)


# Рахує подію, якщо можна; ніколи не кидає виняток. Повертає True, коли лічильник збільшено.
def track(request, kind, owner_id, project_id=None):
    """Count one event for the owner's profile (project_id None) or project. Never raises."""
    try:
        if not counts_for(request, owner_id):
            return False
        if not first_today(request, kind, f"p{project_id}" if project_id else f"u{owner_id}"):
            return False
        add(kind, owner_id, project_id)
        return True
    except Exception as error:  # noqa: BLE001 - a counter must never break the page or the redirect
        logger.error("insight counter failed (%s): %s", kind, type(error).__name__)
        return False
