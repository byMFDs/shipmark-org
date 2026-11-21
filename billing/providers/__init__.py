"""Вибір адаптера провайдера; модулі провайдерів імпортуються лише тут і лише коли їх викликають.

With billing off nothing calls `get_provider()` in normal requests, so neither `stripe` nor the Paddle client is
imported (a test checks). Account deletion may still call it for a subscription left from before the switch-off.
"""
from django.conf import settings

from billing import flags

from .base import ProviderError


# Повертає адаптер провайдера за назвою (типово — з налаштувань).
def get_provider(name=None):
    name = name or flags.provider_name()
    if name == "stripe":
        from .stripe import StripeProvider

        return StripeProvider()
    if name == "paddle":
        from .paddle import PaddleProvider

        return PaddleProvider()
    if name == "fake" and settings.DEBUG:
        from .fake import FakeProvider

        return FakeProvider()
    raise ProviderError("No billing provider is configured.")
