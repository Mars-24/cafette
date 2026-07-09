from django.db.models.signals import post_save
from django.dispatch import receiver
from accounts.models import CustomUser
from .shell import sync_staff_profile


@receiver(post_save, sender=CustomUser)
def create_or_update_staff_profile(sender, instance, created, **kwargs):
    """
    Ensure StaffProfile exists ONLY for staff users.
    """
    sync_staff_profile(instance)