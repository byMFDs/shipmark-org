"""Адмінка Billing (лише суперкористувачі): тарифи й ціни, підписки з ручним Pro, журнал подій, стан вебхуків.

Every change goes to AuditLog. With BILLING_ENABLED off the section is hidden.
A price change creates new provider prices (billing/pricing.py); the Pricing page shows
only prices the provider confirmed.
"""
import re
from datetime import timedelta
from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.db.models import Count, Max
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from unfold.admin import ModelAdmin
from unfold.decorators import action
from unfold.widgets import UnfoldAdminTextInputWidget, UnfoldBooleanWidget

from moderation import audit

from . import flags, pricing, services
from .models import BillingEvent, Plan, Subscription
from .providers.base import ProviderError


# Чи бачити розділ Billing: активний суперкористувач і ввімкнений Pro.
def sidebar_permission(request):
    user = getattr(request, "user", None)
    if not (user and user.is_active and user.is_superuser):
        return False
    return flags.enabled()


# Спільні права: лише суперкористувачі й лише коли розділ доречний.
class SuperuserOnly:
    # Видимість розділу в адмінці.
    def has_module_permission(self, request):
        return sidebar_permission(request)

    # Перегляд.
    def has_view_permission(self, request, obj=None):
        return sidebar_permission(request)

    # Видалення вручну заборонене (історія й журнал лишаються).
    def has_delete_permission(self, request, obj=None):
        return False


# Поля тарифу, які редагує адмінка (джерело для журналу змін; не залежить від згенерованого класу форми).
PLAN_FIELDS = ("code", "name", "description", "currency", "monthly_amount", "yearly_amount", "is_active", "order")
PRICE_FIELDS = ("monthly_amount", "yearly_amount")
PRICE_PATTERN = re.compile(r"^(-?)(\d{1,9})(?:[.,](\d{1,9}))?$")


# Поле ціни: людина вводить 9.99 або 9,99; повертає Decimal (у центи переводить форма, бо знає валюту).
class PriceField(forms.CharField):
    """Accepts a dot or a comma as the decimal separator; no thousands separators, no exponent, never a float."""

    # Текстове поле Unfold з десятковою клавіатурою на телефоні.
    def __init__(self, **kwargs):
        kwargs.setdefault("widget", UnfoldAdminTextInputWidget(attrs={"inputmode": "decimal", "autocomplete": "off"}))
        super().__init__(max_length=24, **kwargs)

    # Розбирає текст у Decimal або пояснює, що не так.
    @staticmethod
    def parse(text):
        match = PRICE_PATTERN.match(str(text).strip().replace("\u00a0", ""))
        if not match:
            raise forms.ValidationError(_("Enter a price like 9.99 or 9,99 (digits and one dot or comma)."),
                                        code="invalid")
        sign, whole, fraction = match.groups()
        value = Decimal(f"{whole}.{fraction or '0'}")
        if sign or value <= 0:
            raise forms.ValidationError(_("The price must be greater than zero."), code="min_value")
        return value

    # Перевіряє й повертає Decimal (порожнє поле зупиняє стандартна перевірка required).
    def clean(self, value):
        value = super().clean(value)
        return self.parse(value) if value else None

    # Змінилося, лише якщо змінилось саме число (9.90 і 9,9 — те саме).
    def has_changed(self, initial, data):
        try:
            return self.parse(initial) != self.parse(data)
        except forms.ValidationError:
            return str(initial or "").strip() != str(data or "").strip()


# Форма тарифу: ціни у звичайному вигляді (9.99), у базі — мінімальні одиниці; підтвердження різкої зміни ціни.
class PlanForm(forms.ModelForm):
    monthly_amount = PriceField(label=_("Monthly price"),
                                help_text=_("For example 9.99 or 9,99. Stored in the currency's smallest unit."))
    yearly_amount = PriceField(label=_("Yearly price"),
                               help_text=_("For example 99.90 or 99,90. Stored in the currency's smallest unit."))
    confirm_big_change = forms.BooleanField(
        required=False, label=_("Yes, I mean this price"), widget=UnfoldBooleanWidget,
        help_text=_("Needed when a price changes more than 3 times up or down (a misplaced decimal point is the usual cause)."),
    )

    # Поля тарифу.
    class Meta:
        model = Plan
        fields = PLAN_FIELDS

    # Показує збережені центи як звичайну ціну (999 -> 9.99), щоб повторне збереження нічого не змінило.
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in PRICE_FIELDS:
            stored = self.initial.get(field)
            if isinstance(stored, int) and self.instance.pk:
                self.initial[field] = pricing.plain_amount(stored, self.instance.currency)

    # Перевіряє валюту, переводить ціни в мінімальні одиниці й ловить підозрілу зміну ціни.
    def clean(self):
        data = super().clean()
        currency = (data.get("currency") or "").strip().lower()
        data["currency"] = currency
        decimals = None
        if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
            self.add_error("currency", _("Use a three-letter ISO code, e.g. usd."))
        elif (decimals := pricing.input_decimals(currency)) is None:
            self.add_error("currency", _(
                "%(code)s is not in the list of known currencies, so the price cannot be converted safely. Use a "
                "common currency such as usd, eur, gbp or uah, or add the code to billing/pricing.py.")
                % {"code": currency.upper()})
        for field in PRICE_FIELDS:
            value = data.get(field)
            if not isinstance(value, Decimal):
                continue
            # Every branch below either stores whole minor units or adds an error (which drops the Decimal).
            if decimals is None:
                self.add_error(field, _("Fix the currency first: without it the price cannot be converted."))
                continue
            if -value.normalize().as_tuple().exponent > decimals:
                self.add_error(field, _("%(code)s has no smaller units: enter a whole number.") % {"code": currency.upper()}
                               if decimals == 0 else
                               _("Use at most %(n)s digits after the decimal point.") % {"n": decimals})
                continue
            minor = pricing.to_minor(value, currency)
            if minor > pricing.MAX_MINOR_AMOUNT:
                self.add_error(field, _("Too large: the highest price is %(max)s.") % {
                    "max": pricing.plain_amount(pricing.MAX_MINOR_AMOUNT, currency)})
                continue
            data[field] = minor
        # Only an existing plan has an old price to compare with; a new plan has nothing to confirm.
        if self.instance.pk and not data.get("confirm_big_change"):
            for field in PRICE_FIELDS:
                if pricing.suspicious(getattr(self.instance, field), data.get(field)):
                    self.add_error("confirm_big_change", _(
                        "The new price differs from the old one more than 3 times. Check it and tick the box to confirm."))
                    break
        return data


# Тарифи: ціни, синхронізація з провайдером, підказка про чинних підписників.
@admin.register(Plan)
class PlanAdmin(SuperuserOnly, ModelAdmin):
    form = PlanForm
    list_display = ("name", "code", "monthly", "yearly", "confirmed_prices", "is_active", "updated_at")
    readonly_fields = ("confirmed_prices", "price_ids", "sync_error")
    actions = ["push_prices", "sync_from_provider"]
    fieldsets = (
        (None, {"fields": ("code", "name", "description", "is_active", "order")}),
        (_("Prices"), {
            "fields": ("currency", "monthly_amount", "yearly_amount", "confirm_big_change"),
            "description": _("Saving new prices creates new prices at the payment provider. They apply to NEW "
                             "subscriptions only: current subscribers keep the price they signed up with. The Pricing "
                             "page shows a price only after the provider confirmed it."),
        }),
        (_("At the provider"), {"fields": ("confirmed_prices", "price_ids", "sync_error")}),
    )

    # Зміна та додавання — лише суперкористувач.
    def has_change_permission(self, request, obj=None):
        return sidebar_permission(request)

    # Додавання тарифу.
    def has_add_permission(self, request):
        return sidebar_permission(request)

    # Заповнює валюту нового тарифу з конфігурації.
    def get_changeform_initial_data(self, request):
        return {"currency": settings.BILLING_CURRENCY, **super().get_changeform_initial_data(request)}

    # Розділи форми: підтвердження різкої зміни лише для наявного тарифу; підказка, звідки беруться ID цін.
    def get_fieldsets(self, request, obj=None):
        fieldsets = []
        for name, options in super().get_fieldsets(request, obj):
            options = dict(options)
            if obj is None:
                options["fields"] = tuple(f for f in options["fields"] if f != "confirm_big_change")
            if "price_ids" in options["fields"]:
                options["description"] = self.provider_hint()
            fieldsets.append((name, options))
        return fieldsets

    # Пояснює, що ID цін створює сам сайт під час збереження (для fake — без ключів і мережі).
    def provider_hint(self):
        name = flags.provider_name()  # the section is only reachable with Billing on, so a provider is set
        if name == "fake":
            return _("Local fake provider (DEBUG): saving creates test prices and their ids automatically, there is "
                     "nothing to copy. An active plan then appears on /pricing/ with checkout buttons.")
        return _("Saving creates the prices at %(provider)s and fills in their ids automatically; never copy ids by "
                 "hand. If the provider refused, the error is shown here: fix the cause and use “Push prices to "
                 "the provider”.") % {"provider": name}

    # Ціна за місяць у форматі для людини («$9.99 / mo»).
    @admin.display(description=_("Monthly"), ordering="monthly_amount")
    def monthly(self, plan):
        return _("%(price)s / mo") % {"price": pricing.format_money(plan.monthly_amount, plan.currency, exact=True)}

    # Ціна за рік у форматі для людини («$99.90 / yr»).
    @admin.display(description=_("Yearly"), ordering="yearly_amount")
    def yearly(self, plan):
        return _("%(price)s / yr") % {"price": pricing.format_money(plan.yearly_amount, plan.currency, exact=True)}

    # Ціни, підтверджені поточним провайдером (їх бачить сторінка Pricing).
    @admin.display(description=_("Confirmed by the provider"))
    def confirmed_prices(self, plan):
        name = flags.provider_name()
        data = plan.confirmed_for(name) if name else None
        if not data:
            return _("Not synced yet: Pricing does not offer this plan.")
        month, year = (pricing.format_money(data[p], data["currency"], exact=True) for p in ("month", "year"))
        return f"{month} / {year} ({name})"

    # Id цін провайдера (для звірки в кабінеті провайдера).
    @admin.display(description=_("Provider price ids"))
    def price_ids(self, plan):
        name = flags.provider_name()
        ids = (plan.provider_price_ids or {}).get(name) or {}
        return ", ".join(f"{k}: {v}" for k, v in ids.items()) or "—"

    # Зберігає тариф (новий чи наявний), пише зміни в AuditLog і створює нові ціни в провайдера.
    def save_model(self, request, obj, form, change):
        """Works for add and change: only model fields are compared (PLAN_FIELDS), never form-only fields.

        The Django admin builds the form class from the fieldsets, so `form.Meta.fields` also lists
        `confirm_big_change`, which is not a Plan attribute: reading it from the model crashed every save."""
        before = {}
        if change:
            old = Plan.objects.select_for_update().get(pk=obj.pk)
            for field in ("confirmed", "provider_product_ids", "provider_price_ids", "sync_error"):
                setattr(obj, field, getattr(old, field))
            before = {f: getattr(old, f) for f in PLAN_FIELDS}
        super().save_model(request, obj, form, change)
        after = {f: getattr(obj, f) for f in PLAN_FIELDS}
        changed = {f: (before.get(f), after[f]) for f in after if not change or before.get(f) != after[f]}
        cleaned = getattr(form, "cleaned_data", None) or {}
        extra = {"big_change_confirmed": True} if change and cleaned.get("confirm_big_change", False) else {}
        if changed:
            audit.log("billing.plan.changed" if change else "billing.plan.created", obj, actor=request.user,
                      changes={f: {"old": self._audit_value(f, old_value, before.get("currency")),
                                   "new": self._audit_value(f, new_value, obj.currency)}
                               for f, (old_value, new_value) in changed.items()}, **extra)
        prices_changed = not change or any(f in changed for f in ("currency", *PRICE_FIELDS))
        if prices_changed and flags.enabled():
            self._push(request, obj)

    # Значення для журналу: ціни у звичайному вигляді з валютою («9.99 USD»), решта — як рядок.
    @staticmethod
    def _audit_value(field, value, currency):
        if value is None:
            return None
        if field in PRICE_FIELDS:
            return f"{pricing.plain_amount(value, currency)} {(currency or '').upper()}".strip()
        return str(value)

    # Створює нові ціни в провайдера; помилка лишає старі ціни чинними й показує причину.
    def _push(self, request, plan):
        try:
            changes = pricing.sync_plan(plan, actor=request.user)
        except (ProviderError, LookupError) as error:
            Plan.objects.filter(pk=plan.pk).update(sync_error=str(error)[:200])
            messages.error(request, _("The provider did not accept the new prices (%(error)s). Pricing keeps showing "
                                      "the old prices, which are still the ones charged.") % {"error": str(error)[:120]})
            return
        if changes:
            messages.success(request, _("New prices created at the provider. New subscriptions use them; current "
                                        "subscribers keep their price."))

    # Дія: ще раз створити ціни в провайдера (після помилки).
    @action(description=_("Push prices to the provider"), permissions=["change"])
    def push_prices(self, request, queryset):
        if not flags.enabled():
            messages.error(request, _("Billing is off (BILLING_ENABLED)."))
            return
        for plan in queryset:
            self._push(request, plan)

    # Дія: прочитати ціни з провайдера й показати розбіжність.
    @action(description=_("Sync prices from provider"), permissions=["change"])
    def sync_from_provider(self, request, queryset):
        if not flags.enabled():
            messages.error(request, _("Billing is off (BILLING_ENABLED)."))
            return
        for plan in queryset:
            try:
                matches, _details = pricing.read_back(plan, actor=request.user)
            except (ProviderError, LookupError) as error:
                messages.error(request, _("%(plan)s: the provider could not be read (%(error)s).") % {
                    "plan": plan.name, "error": str(error)[:120]})
                continue
            audit.log("billing.plan.read_back", plan, actor=request.user, matches=matches)
            if matches:
                messages.success(request, _("%(plan)s: the provider charges exactly the prices set here.") % {"plan": plan.name})
            elif not Plan.objects.get(pk=plan.pk).confirmed_for(flags.provider_name()):
                messages.warning(request, _("%(plan)s: the provider prices are unavailable. The plan is hidden from Pricing.") % {"plan": plan.name})
            else:
                messages.warning(request, _("%(plan)s: the provider's prices differ from the ones set here. Pricing now "
                                            "shows the provider's prices; use “Push prices to the provider” to apply "
                                            "yours.") % {"plan": plan.name})


# Форма ручного Pro: людина, тариф, дата завершення, примітка.
class ManualGrantForm(forms.ModelForm):
    # Поля ручної видачі.
    class Meta:
        model = Subscription
        fields = ("user", "plan", "current_period_end", "note")
        labels = {"current_period_end": _("Pro until")}

    # Дата завершення обов'язкова й у майбутньому.
    def clean_current_period_end(self):
        value = self.cleaned_data.get("current_period_end")
        if not value or value <= timezone.now():
            raise forms.ValidationError(_("Choose a date in the future."))
        return value


# Фільтр «живі / завершені».
class LiveFilter(admin.SimpleListFilter):
    title = _("live")
    parameter_name = "live"

    # Варіанти фільтра.
    def lookups(self, request, model_admin):
        return (("yes", _("Live")), ("no", _("Ended")))

    # Застосовує фільтр.
    def queryset(self, request, queryset):
        if self.value() == "yes":
            return queryset.filter(status__in=Subscription.LIVE_STATUSES)
        if self.value() == "no":
            return queryset.exclude(status__in=Subscription.LIVE_STATUSES)
        return queryset


# Підписки: фільтри, пошук, ручне Pro (форма додавання) і його скасування.
@admin.register(Subscription)
class SubscriptionAdmin(SuperuserOnly, ModelAdmin):
    list_display = ("user", "plan", "status", "source", "period", "current_period_end", "cancel_at_period_end",
                    "started_at")
    list_filter = ("status", "source", LiveFilter, "provider", "period")
    search_fields = ("user__username",)
    list_select_related = ("user", "plan")
    raw_id_fields = ("user",)
    actions = ["revoke_manual"]

    # Додавання = ручна видача Pro; Pro має бути увімкнено.
    def has_add_permission(self, request):
        return sidebar_permission(request) and flags.enabled()

    # Підписки не редагуються вручну (провайдер — через вебхуки, ручні — дією).
    def has_change_permission(self, request, obj=None):
        return False

    # Форма додавання — ручна видача.
    def get_form(self, request, obj=None, **kwargs):
        if obj is None:
            kwargs["form"] = ManualGrantForm
        return super().get_form(request, obj, **kwargs)

    # Поля додавання й перегляду.
    def get_fields(self, request, obj=None):
        if obj is None:
            return ("user", "plan", "current_period_end", "note")
        return ("user", "plan", "status", "source", "provider", "period", "amount", "currency", "current_period_end",
                "cancel_at_period_end", "grace_until", "note", "granted_by", "started_at", "ended_at", "last_event_at",
                "external_id", "customer_id", "price_id")

    # Ручна видача через сервіс (AuditLog, джерело manual).
    def save_model(self, request, obj, form, change):
        if change:
            return
        sub = services.grant_manual(form.cleaned_data["user"], form.cleaned_data.get("plan"),
                                    form.cleaned_data["current_period_end"], form.cleaned_data.get("note", ""),
                                    request.user)
        obj.pk = sub.pk

    # Дія: скасувати вручну видане Pro.
    @action(description=_("Revoke manually granted Pro"), permissions=["view"])
    def revoke_manual(self, request, queryset):
        done = sum(services.revoke_manual(sub, request.user) for sub in queryset)
        self.message_user(request, _("Revoked: %(n)s.") % {"n": done})


# Журнал подій вебхуків (лише читання) і сторінка стану вебхуків.
@admin.register(BillingEvent)
class BillingEventAdmin(SuperuserOnly, ModelAdmin):
    list_display = ("received_at", "provider", "event_type", "status", "attempts", "error_text", "subscription")
    list_filter = ("status", "provider", "event_type")
    search_fields = ("event_id", "event_type")
    list_select_related = ("subscription__user",)
    readonly_fields = ("provider", "event_id", "event_type", "occurred_at", "received_at", "processed_at", "status",
                       "attempts", "error", "subscription")
    actions_list = ["webhook_health"]

    # Події не додаються вручну.
    def has_add_permission(self, request):
        return False

    # Події не змінюються вручну.
    def has_change_permission(self, request, obj=None):
        return False

    # Помилка, якщо є (лише назва класу, без даних).
    @admin.display(description=_("Error"))
    def error_text(self, event):
        return event.error or "—"

    # Сторінка «Webhook health»: остання успішна подія, помилки за 7 днів.
    @action(description=_("Webhook health"), url_path="health", permissions=["view"])
    def webhook_health(self, request):
        return TemplateResponse(request, "admin/billing/webhook_health.html", {
            **self.admin_site.each_context(request), "title": _("Webhook health"), "health": webhook_health(),
            "events_url": reverse("admin:billing_billingevent_changelist"),
        })


# Числа стану вебхуків для сторінки й головної адмінки.
def webhook_health():
    week_ago = timezone.now() - timedelta(days=7)
    done = BillingEvent.objects.filter(status__in=BillingEvent.DONE)
    return {
        "provider": flags.provider_name() or "—",
        "last_success": done.aggregate(at=Max("processed_at"))["at"],
        "failed_7d": BillingEvent.objects.filter(status=BillingEvent.Status.FAILED, received_at__gte=week_ago).count(),
        "failed_open": BillingEvent.objects.filter(status=BillingEvent.Status.FAILED).count(),
        "received_7d": BillingEvent.objects.filter(received_at__gte=week_ago).count(),
        "by_status": dict(BillingEvent.objects.filter(received_at__gte=week_ago).values_list("status")
                          .annotate(n=Count("pk")).values_list("status", "n")),
    }


# Картки для головної адмінки (лише коли Pro увімкнено): кількості без чутливих даних.
def dashboard_stats():
    if not flags.enabled():
        return []
    from .models import granting_q

    now = timezone.now()
    week_ago = now - timedelta(days=7)
    pro_users = get_user_model().objects.filter(subscriptions__in=Subscription.objects.filter(granting_q(now))).distinct()
    changelist = reverse("admin:billing_subscription_changelist")
    return [
        {"label": _("Active Pro"), "value": pro_users.count(), "link": changelist + "?live=yes"},
        {"label": _("New Pro, last 7 days"), "value": Subscription.objects.filter(started_at__gte=week_ago).count(),
         "link": changelist},
        {"label": _("Cancellations, last 7 days"),
         "value": Subscription.objects.filter(ended_at__gte=week_ago).count()
         + Subscription.objects.filter(cancel_at_period_end=True, status__in=Subscription.LIVE_STATUSES,
                                       updated_at__gte=week_ago).count(),
         "link": changelist + "?live=no"},
        {"label": _("Billing events with errors"),
         "value": BillingEvent.objects.filter(status=BillingEvent.Status.FAILED).count(),
         "link": reverse("admin:billing_billingevent_changelist") + "?status__exact=failed"},
    ]
