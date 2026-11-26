# Give each translated public document a shareable address without changing anyone's saved language.
from django.conf import settings

from billing import flags as billing_flags
from community import flags as community_flags
from config.site import absolute_url

DOCUMENT_PATHS = frozenset(("/", "/about/", "/how-proof-works/", "/legal/privacy/", "/legal/terms/",
                            "/legal/cookies/", "/community/rules/", "/pricing/",
                            # Fully translated interfaces with public lists (the listed items keep their own text).
                            "/explore/", "/builders/", "/news/", "/support/", "/community/"))


# Build alternate links only for pages with a complete translation of the document.
def document_alternates(path):
    if path not in DOCUMENT_PATHS:
        return []
    if path in ("/community/rules/", "/community/") and not community_flags.enabled():
        return []
    if path == "/pricing/" and not billing_flags.enabled():
        return []
    base = absolute_url(path)
    links = [{"lang_code": code, "location": f"{base}?lang={code}"} for code, _ in settings.LANGUAGES]
    return [*links, {"lang_code": "x-default", "location": base}]
