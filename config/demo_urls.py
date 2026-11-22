# Add a password sign-in page for accounts created by the local demo command.
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.core.exceptions import ValidationError
from django.urls import path
from django.http import HttpResponse

from config.ratelimit import is_limited
from support.antispam import client_ip, ip_key

from config.urls import urlpatterns as site_urls

urlpatterns = list(site_urls)


# Limit the local sign-in form to the accounts marked by setup_local_demo.
class DemoAuthenticationForm(AuthenticationForm):
    # Apply Django's active account check before checking demo membership.
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.groups.filter(name="Shipmark local demo").exists():
            raise ValidationError(self.error_messages["invalid_login"], code="invalid_login",
                                  params={"username": self.username_field.verbose_name})


# Limit local password attempts, including when the developer tests from a phone.
class DemoLoginView(LoginView):
    authentication_form = DemoAuthenticationForm
    template_name = "accounts/demo_login.html"

    # Count password submissions before asking Django to check the credentials.
    def post(self, request, *args, **kwargs):
        if is_limited("demo-login", ip_key(client_ip(request)), limit=20, window=900):
            return HttpResponse(status=429)
        return super().post(request, *args, **kwargs)


if settings.DEBUG and settings.DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3":
    urlpatterns.insert(0, path("_dev/login/", DemoLoginView.as_view(), name="demo_login"))
