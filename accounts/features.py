"""The single place that checks what an account can use: what is always free and what Shipmark Pro adds.

One answer to "may this person use this feature?". Templates, views and the admin ask `can_use(user, feature)` and
never look at a subscription themselves. Free features are free for everyone, always (with billing on or off): a
test lists them and fails if one of them is ever put behind Pro. Pro features need a subscription (or a manual grant)
that `billing.entitlements` confirms; with BILLING_ENABLED off nobody has them and no query is made.
Checks, hallmarks and their history are never paid (internal project notes section 1).

PRO_FEATURES_FOR_ALL (on by default) opens every Pro feature to every signed-in person without a subscription. It is
read only here (`pro_features_open`). The purple Pro mark and the admin's Pro queue mark (STATUS_MARKS) still need a
real subscription, so nobody looks like a paying member who is not one.
"""
from django.conf import settings

# ---------- Pro (upgrade part 7) ----------
# Extended insights: 12 weeks of history.
INSIGHTS_HISTORY = "insights_history"
# Extended insights: a breakdown for every project.
INSIGHTS_PROJECTS = "insights_projects"
# Up to 10 pinned projects (3 for free).
PINNED_PROJECTS_10 = "pinned_projects_10"
# A profile page accent from ready-made palettes.
PROFILE_ACCENTS = "profile_accents"
# A printable portfolio page to save as PDF.
PORTFOLIO_PDF = "portfolio_pdf"
# Extra styles for the profile's SVG badge.
BADGE_STYLES = "badge_styles"
# A Pro mark in the admin's Featured candidate queue (the team still makes the choice).
FEATURED_QUEUE = "featured_queue"
# A "Pro" mark next to the name (the person can turn it off).
PRO_BADGE = "pro_badge"

PRO_FEATURES = frozenset({INSIGHTS_HISTORY, INSIGHTS_PROJECTS, PINNED_PROJECTS_10, PROFILE_ACCENTS, PORTFOLIO_PDF,
                          BADGE_STYLES, FEATURED_QUEUE, PRO_BADGE})

# ---------- Free forever (never behind Pro; billing.tests.FreeForeverTests) ----------
VERIFICATION = "verification"  # repository and domain checks, uptime checks
HALLMARKS = "hallmarks"  # earning and showing hallmarks and stamps
HALLMARK_HISTORY = "hallmark_history"  # stamp dates, Proof wall
DISCOVER_LISTING = "discover_listing"  # being shown in Discover and For You
BUILDERS_LISTING = "builders_listing"  # being shown in the Builders directory
RANKING = "ranking"  # the same ranking rules for everyone
CONTACT = "contact"  # the Contact button
INSIGHTS_THIS_WEEK = "insights_this_week"  # this week and the week before
PINNED_PROJECTS_3 = "pinned_projects_3"  # three pinned projects
BADGE_CLASSIC = "badge_classic"  # the classic and builder SVG badges
DATA_EXPORT = "data_export"  # download my data, delete my account

FREE_FEATURES = frozenset({VERIFICATION, HALLMARKS, HALLMARK_HISTORY, DISCOVER_LISTING, BUILDERS_LISTING, RANKING,
                           CONTACT, INSIGHTS_THIS_WEEK, PINNED_PROJECTS_3, BADGE_CLASSIC, DATA_EXPORT})

FEATURES = PRO_FEATURES | FREE_FEATURES

# Pro features that say "this person pays" rather than add a tool: never opened to everyone.
STATUS_MARKS = frozenset({PRO_BADGE, FEATURED_QUEUE})

FREE_PINS = 3
PRO_PINS = 10


# Whether every Pro tool is open to all signed-in people right now (the PRO_FEATURES_FOR_ALL setting).
def pro_features_open():
    return bool(getattr(settings, "PRO_FEATURES_FOR_ALL", True))


# Whether the Pro tools exist on the site at all: open to everyone, or sold through a live subscription.
def pro_features_offered():
    from billing import flags

    return pro_features_open() or flags.enabled()


# Whether the person may use a feature: free ones always, Pro ones for everyone while open, otherwise with Pro.
def can_use(user, feature):
    """True when `user` may use `feature`. An unknown feature name is a programming error."""
    if feature in FREE_FEATURES:
        return True
    if feature not in PRO_FEATURES:
        raise ValueError(f"Unknown feature: {feature}")
    if feature not in STATUS_MARKS and pro_features_open() and getattr(user, "is_authenticated", False):
        return True
    from billing.entitlements import is_pro

    return is_pro(user)


# How many projects the person can pin.
def pinned_limit(user):
    return PRO_PINS if can_use(user, PINNED_PROJECTS_10) else FREE_PINS


# Expression for the people list (admin): whether the person at `user_ref` has a Pro feature; None when Pro is off.
def holders_expression(feature, user_ref="pk"):
    if feature not in PRO_FEATURES:
        raise ValueError(f"Not a Pro feature: {feature}")
    from billing.entitlements import holders_exists

    return holders_exists(user_ref)
