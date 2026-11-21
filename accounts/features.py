"""Єдина точка перевірки можливостей акаунта: що безкоштовне завжди і що дає Shipmark Pro.

One answer to "may this person use this feature?". Templates, views and the admin ask `can_use(user, feature)` and
never look at a subscription themselves. Free features are free for everyone, always (with billing on or off): a
test lists them and fails if one of them is ever put behind Pro. Pro features need a subscription (or a manual grant)
that `billing.entitlements` confirms; with BILLING_ENABLED off nobody has them and no query is made.
Checks, hallmarks and their history are never paid (internal project notes section 1).
"""

# ---------- Pro (upgrade part 7) ----------
# Розширена статистика: історія за 12 тижнів.
INSIGHTS_HISTORY = "insights_history"
# Розширена статистика: розбивка по кожному проєкту.
INSIGHTS_PROJECTS = "insights_projects"
# До 10 закріплених проєктів (безкоштовно 3).
PINNED_PROJECTS_10 = "pinned_projects_10"
# Акцент сторінки профілю з готових палітр.
PROFILE_ACCENTS = "profile_accents"
# Друкована сторінка портфоліо для збереження в PDF.
PORTFOLIO_PDF = "portfolio_pdf"
# Додаткові стилі SVG-бейджа профілю.
BADGE_STYLES = "badge_styles"
# Позначка Pro в черзі кандидатів Featured в адмінці (вибір усе одно робить команда).
FEATURED_QUEUE = "featured_queue"
# Значок «Pro» біля імені (людина може його вимкнути).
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

FREE_PINS = 3
PRO_PINS = 10


# Чи може людина користуватися можливістю: безкоштовне — завжди, Pro — лише з підпискою.
def can_use(user, feature):
    """True when `user` may use `feature`. An unknown feature name is a programming error."""
    if feature in FREE_FEATURES:
        return True
    if feature not in PRO_FEATURES:
        raise ValueError(f"Unknown feature: {feature}")
    from billing.entitlements import is_pro

    return is_pro(user)


# Скільки проєктів людина може закріпити.
def pinned_limit(user):
    return PRO_PINS if can_use(user, PINNED_PROJECTS_10) else FREE_PINS


# Вираз для списку людей (адмінка): чи має людина за шляхом `user_ref` можливість Pro; None, коли Pro вимкнено.
def holders_expression(feature, user_ref="pk"):
    if feature not in PRO_FEATURES:
        raise ValueError(f"Not a Pro feature: {feature}")
    from billing.entitlements import holders_exists

    return holders_exists(user_ref)
