"""Повертає 404 для вимкнених платіжних маршрутів до CSRF та перенаправлень."""
from django.http import Http404

from . import flags


# Приховує Pricing, Billing і PDF, а також локальні маршрути fake поза режимом розробки.
class BillingAvailabilityMiddleware:
    # Зберігає наступний обробник запиту.
    def __init__(self, get_response):
        self.get_response = get_response

    # Перевіряє доступність до обробки сесії, CSRF і прийняття Умов.
    def __call__(self, request):
        path = request.path_info.rstrip("/")
        if path.startswith("/billing/") or path in ("/pricing", "/settings/billing", "/settings/portfolio"):
            if not flags.enabled() or (path.startswith("/billing/fake/") and flags.provider_name() != "fake"):
                raise Http404
        return self.get_response(request)
