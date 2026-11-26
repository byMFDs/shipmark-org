"""Pro routes. Until BILLING_CHECKOUT_OPEN, checkout redirects to "coming soon"; BILLING_ENABLED off hides the rest."""
from django.urls import path

from . import views

app_name = "billing"

urlpatterns = [
    path("pricing/", views.pricing_page, name="pricing"),
    path("billing/checkout/", views.checkout, name="checkout"),
    path("billing/coming-soon/", views.coming_soon, name="coming_soon"),
    path("billing/thanks/", views.thanks, name="thanks"),
    path("billing/portal/", views.portal, name="portal"),
    path("billing/cancel/", views.cancel, name="cancel"),
    path("billing/webhook/<slug:provider>/", views.webhook, name="webhook"),
    path("settings/billing/", views.settings_page, name="settings"),
    # Local development only (DEBUG + BILLING_PROVIDER=fake): a pretend checkout and portal on this site.
    path("billing/fake/checkout/<str:token>/", views.fake_checkout, name="fake_checkout"),
    path("billing/fake/portal/", views.fake_portal, name="fake_portal"),
]
