"""Template variables for Pro: whether subscriptions are on and whether the Pro tools exist (no database queries)."""
from django.urls import reverse

from accounts.features import pro_features_offered

from . import flags


# Add `billing_enabled`, `pro_offered` (without either templates show nothing about Pro) and `pro_buy_url`, the
# address of every Buy / Get Pro / See Pro button.
def billing(request):
    return {"billing_enabled": flags.enabled(), "pro_offered": pro_features_offered(),
            "pro_buy_url": reverse(flags.buy_route())}
