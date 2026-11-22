"""Choose the provider adapter; provider modules are imported only here and only when called.

With billing off nothing calls `get_provider()` in normal requests, so neither `stripe` nor the Paddle client is
imported (a test checks). Account deletion may still call it for a subscription left from before the switch-off.
"""
from django.conf import settings

from billing import flags

from .base import ProviderError


# Return the provider adapter by name (by default from the settings).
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
