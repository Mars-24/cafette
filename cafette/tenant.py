from django.db import models
from .context import is_admin_request, get_current_organization


class TenantQuerySet(models.QuerySet):
    def for_current_org(self):
        # Admin bypass: return unfiltered queryset
        if is_admin_request():
            return self

        org = get_current_organization()
        if org is None:
            return self.none()

        path = getattr(self.model, "TENANT_FILTER", None)
        if not path:
            raise AttributeError(f"{self.model.__name__} must define TENANT_FILTER")

        return self.filter(**{path: org})


class TenantManager(models.Manager):
    def get_queryset(self):
        qs = TenantQuerySet(self.model, using=self._db)
        return qs.for_current_org()

