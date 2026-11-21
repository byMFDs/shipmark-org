"""Settings of the billing app."""
from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


# The Shipmark Pro subscription app.
class BillingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "billing"
    verbose_name = _("Billing")
