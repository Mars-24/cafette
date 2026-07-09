from django.utils.deprecation import MiddlewareMixin
from organizations.models import Organization
from cafette.context import set_current_organization


class CurrentOrganizationMiddleware(MiddlewareMixin):

    def process_request(self, request):

        user = request.user
        current_organization = None
        available_organizations = Organization.objects.none()

        if not user.is_authenticated:
            set_current_organization(None)
            request.current_organization = None
            request.available_organizations = available_organizations
            return

        profile = getattr(user, "profile", None)

        # -------------------------------------------------
        # 1️⃣ Platform Admin / Superuser
        # -------------------------------------------------
        if user.is_superuser or user.is_platform_admin:
            available_organizations = Organization.objects.all()

            if profile and profile.current_organization:
                current_organization = profile.current_organization
            else:
                current_organization = available_organizations.first()
                if profile and current_organization:
                    profile.current_organization = current_organization
                    profile.save(update_fields=["current_organization"])

        # -------------------------------------------------
        # 2️⃣ Regular users (org-based access only)
        # -------------------------------------------------
        else:
            # Fetch organizations via roles
            available_organizations = Organization.objects.filter(
                user_roles__user=user
            ).distinct()

            if not available_organizations.exists():
                # User has no organization roles
                current_organization = None

            elif profile and profile.current_organization in available_organizations:
                current_organization = profile.current_organization

            else:
                current_organization = available_organizations.first()
                if profile and current_organization:
                    profile.current_organization = current_organization
                    profile.save(update_fields=["current_organization"])

        # -------------------------------------------------
        # Set global context
        # -------------------------------------------------
        set_current_organization(current_organization)

        request.current_organization = current_organization
        request.available_organizations = available_organizations
        
        # print('available_organizations : ', available_organizations)
        # print('current_organization : ', current_organization)
