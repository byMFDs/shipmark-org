"""Template variables for Pro: whether subscriptions are on and whether the Pro tools exist (no database queries)."""
from accounts.features import pro_features_offered

from . import flags


# Add `billing_enabled` and `pro_offered` to every template; without either templates show nothing about Pro.
def billing(request):
    return {"billing_enabled": flags.enabled(), "pro_offered": pro_features_offered()}
