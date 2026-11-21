"""Змінні шаблонів для Pro: чи ввімкнено підписки (без запитів до бази)."""
from . import flags


# Додає `billing_enabled` у кожен шаблон; без прапорця шаблони не показують нічого про Pro.
def billing(request):
    return {"billing_enabled": flags.enabled()}
