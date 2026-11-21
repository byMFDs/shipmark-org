"""Спільний інтерфейс платіжного провайдера й нормалізовані дані (події, стан підписки, ціна).

Every provider (Stripe, Paddle, the local fake) turns its own objects into these few dataclasses, so the rest of the
app (webhook processing, the lifecycle, the admin price sync) never sees a provider's field names.
Providers talk only to their own FIXED API hosts (internal project notes section 6): no address here comes from a user.
"""
from dataclasses import dataclass
from datetime import datetime, timezone as dt_timezone


# Підпис вебхука не пройшов перевірку (або його немає, або мітка часу стара).
class InvalidSignature(Exception):
    pass


# Провайдер відповів помилкою чи недоступний; повідомлення без секретів і платіжних даних.
class ProviderError(Exception):
    pass


# Стан підписки так, як його бачить провайдер, у внутрішніх назвах.
@dataclass
class SubscriptionState:
    external_id: str
    customer_id: str = ""
    status: str | None = None  # Subscription.Status value; None = not a state we keep (e.g. Stripe "incomplete")
    period: str = ""
    price_id: str = ""
    amount: int | None = None
    currency: str = ""
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False
    user_id: int | None = None


# Одна подія вебхука у внутрішньому вигляді.
@dataclass
class ProviderEvent:
    id: str
    type: str  # the provider's own name, kept for the log
    kind: str  # checkout | subscription | payment_failed | refund | ignored
    occurred_at: datetime
    subscription: SubscriptionState | None = None
    subscription_id: str = ""
    customer_id: str = ""
    user_id: int | None = None
    refund_full: bool = False
    invoice_id: str = ""
    payment_intent_id: str = ""


# Ціна в провайдера: id, сума в мінімальних одиницях, валюта, період, чи активна.
@dataclass
class Price:
    price_id: str
    amount: int
    currency: str
    period: str
    active: bool = True


# Незавершена оплата в провайдера, яку можна відкрити повторно або закрити.
@dataclass(frozen=True)
class CheckoutSession:
    id: str
    url: str


# Базовий клас провайдера: що має вміти кожен адаптер.
class Provider:
    name = ""

    # Чи задано ключі, без яких провайдер не працює.
    def configured(self):
        raise NotImplementedError

    # Створює сесію оплати на сторінці провайдера.
    def create_checkout(self, *, user, plan, period, customer_id, success_url, cancel_url):
        raise NotImplementedError

    # Закриває стару спробу оплати або повертає id підписки, якщо оплата вже відбулася.
    def expire_checkout(self, checkout_id):
        raise NotImplementedError

    # Створює посилання на портал керування підпискою (картка, рахунки, скасування).
    def create_portal(self, *, customer_id, subscription_id, return_url):
        raise NotImplementedError

    # Перевіряє підпис і розбирає тіло вебхука на події; без підпису — InvalidSignature.
    def parse_webhook(self, body, headers):
        raise NotImplementedError

    # Створює продукт тарифу в провайдера, якщо його ще немає; повертає його id.
    def ensure_product(self, plan):
        raise NotImplementedError

    # Створює нову ціну для періоду.
    def create_price(self, *, plan, product_id, period, amount, currency):
        raise NotImplementedError

    # Архівує стару ціну (нові оплати її не бачать, чинні підписки лишаються на ній).
    def archive_price(self, price_id):
        raise NotImplementedError

    # Читає ціну з провайдера.
    def read_price(self, price_id):
        raise NotImplementedError

    # Скасовує підписку: наприкінці періоду або одразу.
    def cancel(self, subscription_id, *, at_period_end):
        raise NotImplementedError

    # Читає поточний стан підписки (для щоденної звірки).
    def fetch_subscription(self, subscription_id):
        raise NotImplementedError

    # Знаходить підписку за точним рахунком або платежем для повернення коштів.
    def refund_subscription_id(self, event):
        return event.subscription_id


# Перетворює секунди Unix на datetime у UTC.
def from_timestamp(value):
    if value in (None, ""):
        return None
    return datetime.fromtimestamp(int(value), tz=dt_timezone.utc)


# Розбирає дату ISO 8601 (Paddle) у datetime з часовим поясом.
def from_iso(value):
    if not value:
        return None
    text = str(value).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt_timezone.utc)


# Число користувача з метаданих провайдера (None, якщо його немає або воно не число).
def user_id_from(value):
    try:
        number = int(str(value))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None
