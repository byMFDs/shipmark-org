"""Return 404 for switched-off payment routes before CSRF and redirects."""
from django.http import Http404

from . import flags


# Hide Pricing, Billing and PDF, plus the local fake routes outside development.
class BillingAvailabilityMiddleware:
    # Keep the next request handler.
    def __init__(self, get_response):
        self.get_response = get_response

    # Check availability before CSRF and terms acceptance can answer for the view.
    def __call__(self, request):
        path = request.path_info.rstrip("/")
        if path.startswith("/billing/") or path in ("/pricing", "/settings/billing", "/settings/portfolio"):
            if not flags.enabled() or (path.startswith("/billing/fake/") and flags.provider_name() != "fake"):
                raise Http404
        return self.get_response(request)
