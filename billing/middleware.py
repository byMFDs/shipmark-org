"""Return 404 for switched-off payment routes before CSRF and redirects."""
from django.http import Http404
from django.shortcuts import redirect

from accounts.features import pro_features_offered

from . import flags

# Routes that answer with billing off: Pricing (read-only), "coming soon", and checkout (it sends people there).
OPEN_WHILE_OFF = ("/pricing", "/billing/coming-soon", "/billing/checkout")


# Hide Billing and the provider routes while subscriptions are off, plus the local fake routes outside development.
class BillingAvailabilityMiddleware:
    # Keep the next request handler.
    def __init__(self, get_response):
        self.get_response = get_response

    # Check availability before CSRF and terms acceptance can answer for the view.
    def __call__(self, request):
        path = request.path_info.rstrip("/")
        if path.startswith("/billing/fake/checkout/") and not flags.checkout_open():
            return redirect("billing:coming_soon")  # the pretend payment page never shows while buying is closed
        if path == "/settings/portfolio":
            if not pro_features_offered():
                raise Http404
        elif path.startswith("/billing/") or path in ("/pricing", "/settings/billing"):
            if path.startswith("/billing/fake/") and flags.provider_name() != "fake":
                raise Http404
            if not flags.enabled() and path not in OPEN_WHILE_OFF:
                raise Http404
        return self.get_response(request)
