from django.db.models.signals import post_save
from django.dispatch import receiver

from cards.shell import generate_card_for_profile
from .utils import create_employee_access, create_parent_access, create_student_access
from .models import *
from stores.models import Store

from django.db.models.signals import post_save
from django.dispatch import receiver

@receiver(post_save, sender=Organization)
def ensure_store_exists(sender, instance, **kwargs):
    """
    Ensure that a Store exists for every Organization.
    Creates it if missing.
    """
    # Check if the Store exists
    if not hasattr(instance, "store"):
        Store.objects.create(
            organization=instance,
            name=f"{instance.name} Store",
            address=instance.address or ""
        )


@receiver(post_save, sender=StudentProfile)
def create_card_for_student(sender, instance, created, **kwargs):
    if created:
        generate_card_for_profile(instance)
        # create_student_access(instance)


@receiver(post_save, sender=EmployeeProfile)
def create_card_for_employee(sender, instance, created, **kwargs):
    if created:
        generate_card_for_profile(instance)
        create_employee_access(instance)


@receiver(post_save, sender=ParentProfile)
def create_card_for_parent(sender, instance, created, **kwargs):
    if created:
        create_parent_access(instance)