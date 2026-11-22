"""The Notifications section form in settings: email categories and a custom address."""
from django import forms
from django.utils.translation import gettext_lazy as _

from .models import EmailPreferences


# Category switches and an optional other address (confirmed through a link).
class NotificationsForm(forms.ModelForm):
    """Categories and an optional other address. A new address is used only after its signed link is opened."""

    # Fields and labels.
    class Meta:
        model = EmailPreferences
        fields = ("digest", "project_alerts", "new_followers", "news", "custom_email")
        labels = {
            "digest": _("Weekly digest"),
            "project_alerts": _("Project status"),
            "new_followers": _("New followers"),
            "news": _("Shipmark news"),
            "custom_email": _("Send to another address"),
        }
        help_texts = {
            "digest": _("On Mondays: your views, streak, marks and what people you follow shipped. Only when there is something to say."),
            "project_alerts": _("When a domain stops verifying, a site stops answering or comes back, or Steady changes."),
            "new_followers": _("At most one email a day."),
            "news": _("Rare announcements about the product."),
            "custom_email": _("Leave empty to use the email of your GitHub account. We send a link to confirm a new address."),
        }
        widgets = {
            "custom_email": forms.EmailInput(attrs={"autocomplete": "email", "class": "input"}),
            "digest": forms.CheckboxInput(attrs={"class": "checkbox", "aria-describedby": "id_digest_hint"}),
            "project_alerts": forms.CheckboxInput(attrs={"class": "checkbox", "aria-describedby": "id_project_alerts_hint"}),
            "new_followers": forms.CheckboxInput(attrs={"class": "checkbox", "aria-describedby": "id_new_followers_hint"}),
            "news": forms.CheckboxInput(attrs={"class": "checkbox", "aria-describedby": "id_news_hint"}),
        }

    # Remove spaces around the address.
    def clean_custom_email(self):
        return (self.cleaned_data.get("custom_email") or "").strip()
