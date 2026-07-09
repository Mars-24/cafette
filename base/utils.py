import time
from django.db import connection, OperationalError, InterfaceError
from django.core.cache import cache
from django.contrib import admin
from functools import lru_cache
from django.utils import timezone
from organizations.utils import *
from stores.utils import *
from cards.utils import *


# utils.py
MODEL_IMPORT_MAP = {
    "ParentProfile": {
        "model": ParentProfile,
        "import_func": import_parents_from_csv
    },
    "StudentProfile": {
        "model": StudentProfile,
        "import_func": import_students_from_csv
    },
    "EmployeeProfile": {
        "model": EmployeeProfile,
        "import_func": import_employees_from_csv
    },
    "Product": {
        "model": Product,
        "import_func": import_products_from_csv
    },
    "Sale": {
        "model": Sale,
        "import_func": import_sales_from_csv
    },
    "Classroom": {
        "model": Classroom,
        "import_func": import_classrooms_from_csv
    },
    "CardAccount": {
        "model": CardAccount,
        "import_func": import_card_accounts_from_csv
    },
    "InventoryMovement": {
        "model": InventoryMovement,
        "import_func": create_inventory_movements_from_csv
    },
    "CardRecharge": {
        "model": CardRecharge,
        "import_func": import_card_recharges_from_csv
    },
}


now = timezone.now()

current_date = now.date()
current_week = now.isocalendar()[1]
current_year = now.year

current_month = now.replace(
    day=1, hour=0, minute=0, second=0, microsecond=0
)

start_of_week = now - timezone.timedelta(days=now.weekday())
start_of_week = start_of_week.replace(
    hour=0, minute=0, second=0, microsecond=0
)

# ------------------ DB RETRIES DECORATOR ------------------

def db_retry(max_retries=3, delay=1):
    def decorator(func):
        def wrapper(*args, **kwargs):
            for i in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except (OperationalError, InterfaceError):
                    connection.close()
                    if i == max_retries - 1:
                        raise
                    time.sleep(delay)
        return wrapper
    return decorator


# ------------------ CACHING UTILS ------------------
from django.core.cache import cache


def model_fields(model):
    key = f"model_fields:{model._meta.label_lower}"
    data = cache.get(key)

    if data is not None:
        return data

    data = {
        f.name: {
            "name": f.name,
            "type": f.get_internal_type(),
            "many_to_one": f.many_to_one,
            "many_to_many": f.many_to_many,
            "auto_created": f.auto_created,
            "related_model": f.related_model.__name__ if getattr(f, "related_model", None) else None,
        }
        for f in model._meta.get_fields()
    }

    cache.set(key, data, 3600)
    return data


def model_field_names(model):
    key = f"model_field_names:{model._meta.label_lower}"
    data = cache.get(key)

    if data is not None:
        return data

    data = set(model_fields(model).keys())
    cache.set(key, data, 3600)
    return data


# ------------------ ADMIN ------------------

def model_admin(model):
    key = f"model_admin:{model._meta.label_lower}"
    data = cache.get(key)

    if data is not None:
        return data

    from django.contrib import admin
    data = admin.site._registry.get(model)

    cache.set(key, data, 3600)
    return data


def admin_search_fields(model):
    key = f"admin_search_fields:{model._meta.label_lower}"
    data = cache.get(key)

    if data is not None:
        return data

    data = getattr(model_admin(model), "search_fields", [])
    cache.set(key, data, 3600)
    return data


def admin_list_filter(model):
    key = f"admin_list_filter:{model._meta.label_lower}"
    data = cache.get(key)

    if data is not None:
        return data

    data = getattr(model_admin(model), "list_filter", [])
    cache.set(key, data, 3600)
    return data


def admin_list_display(model):
    key = f"admin_list_display:{model._meta.label_lower}"
    data = cache.get(key)

    if data is not None:
        return data

    admin_obj = model_admin(model)

    data = (
        getattr(admin_obj, "list_display", []),
        set(getattr(admin_obj, "list_display_image_fields", [])),
    )

    cache.set(key, data, 3600)
    return data


# ------------------ ORM OPTIMIZATION ------------------

@lru_cache(maxsize=None)
def select_related_fields(model):
    return [
        f.name for f in model._meta.get_fields()
        if f.many_to_one and not f.auto_created
    ]


@lru_cache(maxsize=None)
def prefetch_related_fields(model):
    return [
        f.name for f in model._meta.get_fields()
        if f.many_to_many
    ]


# ------------------ FK CHOICES ------------------

def fk_choices(model, field_name, ttl=3600):
    key = f"fk_choices:{model.__name__}:{field_name}"
    data = cache.get(key)

    if data is None:
        field = model_fields(model)[field_name]
        qs = field.related_model.objects.all()
        data = [(obj.pk, str(obj)) for obj in qs]
        cache.set(key, data, ttl)

    return data



