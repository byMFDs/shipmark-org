"""Адмінка Billing (лише суперкористувачі): тарифи й ціни, підписки з ручним Pro, журнал подій, стан вебхуків.

Every change goes to AuditLog. With BILLING_ENABLED off the section is hidden.
A price change creates new provider prices (billing/pricing.py); the Pricing page shows
only prices the provider confirmed.
"""
from datetime import timedelta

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


# Форма тарифу: попередження й підтвердження, якщо ціна змінюється більш ніж утричі.
class PlanForm(forms.ModelForm):
    confirm_big_change = forms.BooleanField(
        required=False, label=_("Yes, I mean this price"),
        help_text=_("Needed when a price changes more than 3 times up or down (a typo in cents is the usual cause)."),
    )

    # Поля тарифу.
    class Meta:
        model = Plan
        fields = ("code", "name", "description", "currency", "monthly_amount", "yearly_amount", "is_active", "order")

    # Перевіряє валюту й підозрілу зміну ціни.
    def clean(self):
        data = super().clean()
        currency = (data.get("currency") or "").strip().lower()
        if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
            self.add_error("currency", _("Use a three-letter ISO code, e.g. usd."))
        data["currency"] = currency
        for field in ("monthly_amount", "yearly_amount"):
            if data.get(field) == 0:
                self.add_error(field, _("Enter a price greater than zero."))
        if self.instance.pk and not data.get("confirm_big_change"):
            for field in ("monthly_amount", "yearly_amount"):
                old, new = getattr(self.instance, field), data.get(field)
                if pricing.suspicious(old, new):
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

    # Ціна за місяць у форматі для людини.
    @admin.display(description=_("Monthly"))
    def monthly(self, plan):
        return pricing.format_money(plan.monthly_amount, plan.currency)

    # Ціна за рік у форматі для людини.
    @admin.display(description=_("Yearly"))
    def yearly(self, plan):
        return pricing.format_money(plan.yearly_amount, plan.currency)

    # Ціни, підтверджені поточним провайдером (їх бачить сторінка Pricing).
    @admin.display(description=_("Confirmed by the provider"))
    def confirmed_prices(self, plan):
        name = flags.provider_name()
        data = plan.confirmed_for(name) if name else None
        if not data:
            return _("Not synced yet: Pricing does not offer this plan.")
        return f"{pricing.format_money(data['month'], data['currency'])} / {pricing.format_money(data['year'], data['currency'])} ({name})"

    # Id цін провайдера (для звірки в кабінеті провайдера).
    @admin.display(description=_("Provider price ids"))
    def price_ids(self, plan):
        name = flags.provider_name()
        ids = (plan.provider_price_ids or {}).get(name) or {}
        return ", ".join(f"{k}: {v}" for k, v in ids.items()) or "—"

    # Зберігає тариф, пише зміни в AuditLog і створює нові ціни в провайдера.
    def save_model(self, request, obj, form, change):
        before = {}
        if change:
            old = Plan.objects.select_for_update().get(pk=obj.pk)
            for field in ("confirmed", "provider_product_ids", "provider_price_ids", "sync_error"):
                setattr(obj, field, getattr(old, field))
            before = {f: getattr(old, f) for f in form.Meta.fields}
        super().save_model(request, obj, form, change)
        after = {f: getattr(obj, f) for f in form.Meta.fields}
        changed = {f: {"old": before.get(f), "new": after[f]} for f in after if before.get(f) != after[f]}
        if changed:
            audit.log("billing.plan.changed" if change else "billing.plan.created", obj, actor=request.user,
                      changes={k: {"old": str(v["old"]), "new": str(v["new"])} for k, v in changed.items()})
        prices_changed = not change or any(f in changed for f in ("currency", "monthly_amount", "yearly_amount"))
        if prices_changed and flags.enabled():
            self._push(request, obj)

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
