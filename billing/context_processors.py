"""Template variables for Pro: whether subscriptions are on (no database queries)."""
from . import flags


# Add `billing_enabled` to every template; without the flag templates show nothing about Pro.
def billing(request):
    return {"billing_enabled": flags.enabled()}
