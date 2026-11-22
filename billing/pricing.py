"""Prices: provider sync (new price + archive the old one), reading back, amounts and savings for the Pricing page.

How a price change works (both providers, the same reliable path):
1. The admin saves new amounts on the Plan.
2. `sync_plan` creates NEW prices at the provider with those amounts (Stripe: Price objects; Paddle: prices through
   its API) and reads each one back to confirm the amount and currency the provider will charge.
3. Only then the plan points new checkouts at the new prices, stores the confirmed amounts (`Plan.confirmed`, the only
   source of the Pricing page) and archives the old prices. Existing subscribers stay on the price they signed up with.
4. Any provider error leaves the old prices and the old confirmed amounts in place: the page keeps showing what is
   really charged, and the admin sees the error.
`read_back` ("Sync prices from provider") only reads the current prices and reports a mismatch with the admin amounts.
"""
from decimal import Decimal

from django.core import signing
from django.db import transaction
from django.utils import formats, timezone

from moderation import audit

from .models import Plan
from .providers import get_provider
from .providers.base import ProviderError

ZERO_DECIMAL = {"bif", "clp", "djf", "gnf", "jpy", "kmf", "krw", "mga", "pyg", "rwf", "vnd", "vuv", "xaf", "xof", "xpf"}
THREE_DECIMAL = {"bhd", "jod", "kwd", "omr", "tnd"}
# Currencies with cents that both providers take as "amount x 100". HUF, TWD, ISK and UGX are left out on purpose:
# the providers treat them specially, so the admin form refuses them instead of guessing.
TWO_DECIMAL = {
    "aed", "ars", "aud", "bgn", "brl", "cad", "chf", "cny", "cop", "czk", "dkk", "egp", "eur", "gbp", "gel", "hkd",
    "idr", "ils", "inr", "kes", "kzt", "mad", "mxn", "myr", "ngn", "nok", "nzd", "pen", "php", "pkr", "pln", "ron",
    "rsd", "sar", "sek", "sgd", "thb", "try", "uah", "usd", "zar",
}
SYMBOLS = {"usd": "$", "gbp": "£", "eur": "€", "uah": "₴", "pln": "zł", "brl": "R$", "cad": "CA$", "aud": "A$"}
SUFFIX = {"eur", "pln", "uah"}
SUSPICIOUS_FACTOR = 3
# Upper bound of one charge in minor units (Stripe's 8-digit limit; Paddle accepts it too).
MAX_MINOR_AMOUNT = 99_999_999
OFFER_SALT = "billing.checkout-offer.v1"


# How many decimal places a currency has (2 for usd, 0 for jpy); None for an unknown currency.
def currency_exponent(currency):
    currency = (currency or "").lower()
    if currency in ZERO_DECIMAL:
        return 0
    if currency in THREE_DECIMAL:
        return 3
    if currency in TWO_DECIMAL:
        return 2
    return None


# How many decimals can be typed in the admin (only 2 for 3-decimal currencies: the last digit must be 0).
def input_decimals(currency):
    exponent = currency_exponent(currency)
    return None if exponent is None else min(exponent, 2)


# Normal price (Decimal) -> smallest units (int), exactly, without float; ValueError if that is impossible.
def to_minor(value, currency):
    """Decimal("9.99"), "usd" -> 999. Raises ValueError for an unknown currency or a value with too many decimals."""
    exponent = currency_exponent(currency)
    if exponent is None:
        raise ValueError("unknown currency")
    minor = Decimal(value).scaleb(exponent)
    if minor != minor.to_integral_value():
        raise ValueError("too many decimals")
    return int(minor)


# Smallest units -> normal price for the form field and the log ("9.99", "1500"), without symbol or locale.
def plain_amount(amount, currency):
    if amount is None:
        return ""
    exponent = currency_exponent(currency)
    exponent = 2 if exponent is None else exponent
    return f"{Decimal(amount).scaleb(-exponent):.{exponent}f}"


# Amount in smallest units -> text for people ("$9", "9,50 €"), formatted for the current language.
def format_money(amount, currency, exact=False):
    """`exact` always shows the minor digits ("$9.00"), as the admin list does; Pricing drops ",00"."""
    currency = (currency or "").lower()
    if amount is None:
        return ""
    decimals = 0 if currency in ZERO_DECIMAL else 3 if currency in THREE_DECIMAL else 2
    value = Decimal(amount).scaleb(-decimals)
    whole = value == value.to_integral_value() and not exact
    number = formats.number_format(value, 0 if whole else decimals, use_l10n=True)
    symbol = SYMBOLS.get(currency)
    if symbol is None:
        return f"{number} {currency.upper()}"
    return f"{number} {symbol}" if currency in SUFFIX else f"{symbol}{number}"


# Saving of yearly billing compared with 12 months, in percent (rounded down), or 0.
def yearly_saving(month, year):
    if not month or not year or year >= month * 12:
        return 0
    return int((month * 12 - year) * 100 // (month * 12))


# Whether the new price differs suspiciously from the old one (more than 3 times): confirmation needed.
def suspicious(old, new):
    if not old or not new:
        return False
    return new > old * SUSPICIOUS_FACTOR or new * SUSPICIOUS_FACTOR < old


# Bind the payment form to the currency, amount, period and price the person saw.
def offer_token(plan, provider, period):
    prices = plan.confirmed_for(provider)
    return signing.dumps([plan.pk, provider, period, plan.price_id(provider, period),
                          prices[period], prices["currency"]], salt=OFFER_SALT)


# Read the signed offer and check that this plan is still sold at the same price.
def checkout_offer(token, provider):
    try:
        plan_id, name, period, price_id, amount, currency = signing.loads(token or "", salt=OFFER_SALT, max_age=3600)
    except signing.BadSignature:
        return None
    if name != provider or period not in Plan.Period.values:
        return None
    plan = Plan.objects.filter(pk=plan_id, is_active=True).first()
    prices = plan.confirmed_for(provider) if plan else None
    if not prices or (price_id, amount, currency) != (plan.price_id(provider, period), prices[period], prices["currency"]):
        return None
    return plan, period


# Check availability, cycle and amount by the exact price ID.
def validate_price(price, price_id, period, amount, currency):
    if not price.active or (price.price_id, price.period, price.amount, price.currency.lower()) != (
        price_id, period, amount, currency
    ):
        raise ProviderError("the provider returned a different price or billing period")


# Create new prices at the provider for the plan amounts and confirm them; return the list of changes.
@transaction.atomic
def sync_plan(plan, actor=None, provider_name=None):
    """Raises ProviderError (nothing changed locally) when the provider refuses. Returns [(period, old, new)]."""
    provider = get_provider(provider_name)
    plan = Plan.objects.select_for_update().get(pk=plan.pk)
    name = provider.name
    confirmed = plan.confirmed_for(name) or {}
    targets = {"month": plan.monthly_amount, "year": plan.yearly_amount}
    currency = plan.currency.lower()
    changes = []
    created = {}
    if min(targets.values()) <= 0:
        raise ProviderError("prices must be positive")
    product = provider.ensure_product(plan)
    for period, amount in targets.items():
        if confirmed.get(period) == amount and confirmed.get("currency") == currency and plan.price_id(name, period):
            continue
        price = provider.create_price(plan=plan, product_id=product, period=period, amount=amount, currency=currency)
        checked = provider.read_price(price.price_id)
        validate_price(checked, price.price_id, period, amount, currency)
        created[period] = checked
        changes.append((period, confirmed.get(period), amount))
    if not created and plan.confirmed_for(name):
        return []
    ids = dict((plan.provider_price_ids or {}).get(name) or {})
    history = list((plan.provider_price_ids or {}).get(f"{name}_history") or [])
    old_ids = []
    for period, price in created.items():
        if ids.get(period):
            old_ids.append(ids[period])
            history.append(ids[period])
        ids[period] = price.price_id
    data = dict(plan.confirmed or {})
    data[name] = {"currency": currency, "month": plan.monthly_amount, "year": plan.yearly_amount,
                  "at": timezone.now().isoformat()}
    plan.provider_price_ids = {**(plan.provider_price_ids or {}), name: ids, f"{name}_history": history}
    plan.provider_product_ids = {**(plan.provider_product_ids or {}), name: product}
    plan.confirmed = data
    plan.sync_error = ""
    plan.save(update_fields=["provider_price_ids", "provider_product_ids", "confirmed", "sync_error", "updated_at"])
    if old_ids:
        transaction.on_commit(lambda: _archive_prices(provider, plan, old_ids, actor), robust=True)
    audit.log("billing.plan.price_changed", plan, actor=actor, provider=name, currency=currency,
              old_currency=confirmed.get("currency"),
              changes=[{"period": p, "old": o, "new": n,
                        "old_price": plain_amount(o, confirmed.get("currency") or currency) or None,
                        "new_price": plain_amount(n, currency)} for p, o, n in changes])
    return changes


# Archive old prices only after the new ones are saved, and log a failed archive.
def _archive_prices(provider, plan, price_ids, actor):
    for price_id in price_ids:
        try:
            provider.archive_price(price_id)
        except ProviderError:
            audit.log("billing.plan.archive_failed", plan, actor=actor, provider=provider.name, price_id=price_id)


# Read current prices from the provider and compare them with the admin amounts; update the confirmed amounts.
@transaction.atomic
def read_back(plan, provider_name=None, *, actor=None):
    """Returns (matches: bool, details: dict). The Pricing page then shows what the provider really charges."""
    provider = get_provider(provider_name)
    plan = Plan.objects.select_for_update().get(pk=plan.pk)
    name = provider.name
    details = {}
    for period in ("month", "year"):
        price_id = plan.price_id(name, period)
        if not price_id:
            details[period] = None
            continue
        price = provider.read_price(price_id)
        details[period] = price
    data = dict(plan.confirmed or {})
    before = plan.confirmed_for(name)
    valid = all(price and price.active and price.period == period and price.amount > 0
                and price.price_id == plan.price_id(name, period) for period, price in details.items())
    currency = details["month"].currency.lower() if valid else ""
    valid = bool(currency and currency == details["year"].currency.lower())
    # Large outside changes hide the plan until they are confirmed through the plan form.
    if valid:
        valid = not any(
            details[period].amount != desired
            and suspicious((before or {}).get(period, desired), details[period].amount)
            for period, desired in (("month", plan.monthly_amount), ("year", plan.yearly_amount))
        )
    if valid:
        data[name] = {"currency": currency, "month": details["month"].amount, "year": details["year"].amount,
                      "at": timezone.now().isoformat()}
    else:
        data.pop(name, None)
    plan.confirmed = data
    plan.save(update_fields=["confirmed", "updated_at"])
    after = plan.confirmed_for(name)
    if before != after:
        audit.log("billing.plan.price_changed", plan, actor=actor, provider=name, old=before, new=after,
                  via="provider_sync")
    matches = (valid and details["month"].amount == plan.monthly_amount and details["year"].amount == plan.yearly_amount
               and currency == plan.currency.lower())
    return matches, details


# Plans that can be bought now (active, with prices confirmed by the provider).
def offered_plans(provider_name):
    return [plan for plan in Plan.objects.filter(is_active=True) if plan.confirmed_for(provider_name)]
