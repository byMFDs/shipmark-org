"""Єдина точка перевірки можливостей акаунта (підготовка до Shipmark Pro).

One answer to "may this person use this feature?". Templates and views ask `can_use(user, feature)` instead of
checking a plan themselves, so upgrade part 7 only changes this module (subscription or manual grant) and nothing
that calls it. Until then every signed-in person may use everything. Checks and hallmarks are never a feature
here: they are never paid (internal project notes section 1).
"""

# Розширена статистика: історія за 12 тижнів.
INSIGHTS_HISTORY = "insights_history"
# Розширена статистика: розбивка по кожному проєкту.
INSIGHTS_PROJECTS = "insights_projects"

FEATURES = frozenset({INSIGHTS_HISTORY, INSIGHTS_PROJECTS})


# Чи може людина користуватися можливістю; поки що — так для кожного, хто увійшов.
def can_use(user, feature):
    """True when `user` may use `feature`. An unknown feature name is a programming error."""
    if feature not in FEATURES:
        raise ValueError(f"Unknown feature: {feature}")
    return bool(getattr(user, "is_authenticated", False))
