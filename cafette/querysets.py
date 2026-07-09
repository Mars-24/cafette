
from django.db.models import QuerySet, ForeignKey, OneToOneField, ManyToManyField
from django.db.models.fields.reverse_related import ManyToManyRel
from django.core.exceptions import FieldDoesNotExist
from .context import get_current_organization, is_admin_request

class OrganizationQuerySet(QuerySet):
    def _apply_organization_filter(self):
        qs = self._clone()

        if is_admin_request():
            return qs

        Organization = get_current_organization()
        if not Organization:
            return qs

        # 1. Direct FK / O2O to Organization
        try:
            field = self.model._meta.get_field('Organization')
            if isinstance(field, (ForeignKey, OneToOneField)):
                return qs.filter(Organization=Organization)
        except FieldDoesNotExist:
            pass

        # 2. Direct M2M to Organization
        try:
            field = self.model._meta.get_field('Organizations')
            if isinstance(field, ManyToManyField):
                return qs.filter(Organizations=Organization)
        except FieldDoesNotExist:
            pass

        # 3. Reverse M2M from Organization → this model
        for relation in self.model._meta.related_objects:
            if (
                isinstance(relation, ManyToManyRel)
                and relation.related_model.__name__boolean == 'Organization'
            ):
                # Use the reverse accessor name
                lookup = f"{relation.name}"
                return qs.filter(**{lookup: Organization})

        return qs