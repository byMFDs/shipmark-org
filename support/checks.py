"""Системні перевірки production: пошта підтримки й справжня адреса відвідувача за проксі.

System checks for production (DEBUG off).

- support.W00N: the support notice cannot reach a mailbox.
- config.W001: CLIENT_IP_HEADER is empty, so behind Heroku's router every visitor has the router's address and all
  of them share one rate limit (support form, people search).

They show on `manage.py check`, `migrate` and every other management command, so a missing setting is visible at
deploy. Dev (DEBUG on) prints emails in the terminal on purpose and the test runner keeps them in memory: no warning;
`send_test_email` explains it there.
"""
from django.conf import settings
from django.core.checks import Tags, Warning, register

from .mailcheck import email_problems


@register(Tags.compatibility)
def support_email_check(app_configs, **kwargs):
    """Попередження support.W00N для кожної проблеми з поштою."""
    if settings.DEBUG or settings.EMAIL_BACKEND == "django.core.mail.backends.locmem.EmailBackend":
        return []  # dev prints on purpose; locmem is the test runner's backend
    return [
        Warning(problem, hint="See docs/DEPLOY_NOTES.md, 'Support inbox', and run `python manage.py send_test_email`.",
                id=f"support.W00{index}")
        for index, problem in enumerate(email_problems(), start=1)
    ]


@register(Tags.security, deploy=True)
def client_ip_check(app_configs, **kwargs):
    """Попередження config.W001, якщо в production не задано заголовок з адресою відвідувача."""
    if settings.DEBUG or settings.CLIENT_IP_HEADER:
        return []
    return [Warning(
        "CLIENT_IP_HEADER is empty: behind a proxy (Heroku's router) every visitor has the same address, so all of "
        "them share one rate limit.",
        hint="On Heroku set CLIENT_IP_HEADER=HTTP_X_FORWARDED_FOR (TRUSTED_PROXY_COUNT stays 1). See .env.example.",
        id="config.W001",
    )]
