from django.utils.translation import gettext_lazy as _
from accounts.models import UserOrganizationRole

def get_sidebar_links(user, current_organization=None):
    links = []

    def add_link(name, url, icon, active_class, url_args=None):
        links.append({
            "name": name,
            "url": url,
            "icon": icon,
            "active_class": active_class,
            "url_args": url_args or [],
        })

    if not user.is_authenticated:
        return links
    
    current_org = getattr(
        user.profile, "current_organization", None)

    organization_role = getattr(
        user.profile, "current_organization_role", None)
    
    if organization_role:
        current_role = organization_role.role
        
    else:
        current_role = UserOrganizationRole.objects.filter(user=user, organization=current_org).first()
        user.profile.current_organization_role=current_role
        user.profile.save()

    # print('current_role : ', current_role)

    # Detect the user's main profile, stop at the first one found
    profile_attrs = [
        "parent_profile",
        "student_profile",
        "employee_profile",
        "staff_profile",
    ]
    current_profile = next(
        (getattr(user, attr) for attr in profile_attrs if hasattr(user, attr)),
        None
    )
    
    print(current_profile)
    # ================================
    # HOME / ORGANIZATION LINKS
    # ================================
    if current_role == "parent":
        add_link(_("Home"), "organizations:parent-dashboard", "fa-solid fa-house", "parent_dashboard")
    elif current_role == "cardholder":
        add_link(_("Home"), "organizations:cardholder-dashboard", "fa-solid fa-house", "cardholder_dashboard")
    else:
        add_link(_("Home"), "base:home", "fa-solid fa-house", "home_page")

    if current_role not in ["cardholder", "parent", "employee"]:
        add_link(_("Org. Dashboard"), "organizations:organization-dashboard",
                 "fa-solid fa-table-list", "organization_page")
    # if user.is_platform_admin or current_role == "admin":
    #     add_link(_("Organizations"), "organizations:organization-list",
    #              "fa-solid fa-building", "organizations_page")

    # ================================
    # ROLE-SPECIFIC LINKS
    # ================================
    if current_profile:
        profile_class = current_profile.__class__.__name__

        if current_role == "cardholder":
            # if profile_class == "StudentProfile":
            #     add_link(_("My Parents"), "organizations:parent-profile-list",
            #              "fa-solid fa-user-graduate", "organization_page")
            add_link(_("My Wallet"), "cards:my-card-account",
                     "fa-solid fa-wallet", "card_account_page")
            add_link(_("My Recharges"), "cards:card-recharges",
                     "fa-solid fa-circle-dollar-to-slot", "card_recharge_page")
            add_link(_("My Purchases"), "cards:card-purchases",
                     "fa-solid fa-cart-shopping", "card_purchase_page")
            add_link(_("Menu Offered"), "stores:products-menu",
                     "fa-solid fa-utensils", "products_menu_page")
            # add_link(_("My Profile"), "organizations:student-profile-detail",
            #          "fa-solid fa-user-shield", "student_page", [current_profile.id])

        elif current_role == "parent":
            add_link(_("Recharges"), "cards:card-recharges",
                     "fa-solid fa-circle-dollar-to-slot", "card_recharge_page")
            add_link(_("Purchases"), "cards:card-purchases",
                     "fa-solid fa-cart-shopping", "card_purchase_page")
            add_link(_("Menu Offered"), "stores:products-menu",
                     "fa-solid fa-utensils", "products_menu_page")
            add_link(_("Card Accounts"), "cards:card-accounts",
                     "fa-solid fa-credit-card", "card_account_page")
            add_link(_("Nous contacter"), "base:contact",
                     "fa-solid fa-envelope", "contact_page")

        elif current_role in ["vendor", "cashier", "supervisor"]:
            print('venmo')

            add_link(_("Point of Sale"), "stores:point-of-sale",
                     "fa-solid fa-cash-register", "pos_page")
            add_link(_("Sales"), "stores:sale-list",
                     "fa-solid fa-cart-shopping", "sale_page")
            add_link(_("Products"), "stores:product-list",
                     "fa-solid fa-box", "product_page")
            add_link(_("Sale Analytics"), "stores:sale-analytics",
                     "fa-solid fa-chart-pie", "sale_stats_page")

            if current_role in ["cashier", "supervisor"]:
                add_link(_("Store"), "stores:store-dashboard",
                         "fa-solid fa-store", "store_page")
                add_link(_("Recharges"), "cards:card-recharge-list",
                         "fa-solid fa-circle-dollar-to-slot", "card_recharge_page")
                add_link(_("Wallets"), "cards:card-account-list",
                         "fa-solid fa-wallet", "card_account_page")
                add_link(_("Recharge Analytics"), "cards:card-recharge-analytics",
                         "fa-solid fa-chart-pie", "recharge_stats_page")

            elif current_role == "supervisor":
                add_link(_("Staff Dashboard"), "staff:staff-dashboard",
                         "fa-solid fa-user-tie", "staff_page")
                add_link(_("Store Analytics"), "stores:store-analytics",
                         "fa-solid fa-chart-pie", "store_stats_page")
                add_link(_("Client Analytics"), "organizations:client-analytics",
                         "fa-solid fa-chart-pie", "organization_stats_page")

            add_link(_("My Profile"), "staff:staff-profile-detail",
                     "fa-solid fa-id-badge", "staff_page", [current_profile.id])
    # ================================
    # ADMIN / STAFF LINKS
    # ================================
    if user.is_platform_admin or current_role == "admin":
        add_link(_("Store Dashboard"), "stores:store-dashboard",
                 "fa-solid fa-store", "store_page")
        add_link(_("Cards Dashboard"), "cards:cards-dashboard",
                 "fa-solid fa-credit-card", "card_page")
        add_link(_("Staff Dashboard"), "staff:staff-dashboard",
                 "fa-solid fa-user-tie", "staff_page")
        add_link(_("Users"), "accounts:user-list",
                 "fa-solid fa-user-alt", "users_page")
        add_link(_("Parents"), "organizations:parent-profile-list",
                 "fa-solid fa-user-shield", "parents_page")
        add_link(_("Students"), "organizations:student-profile-list",
                 "fa-solid fa-user-graduate", "students_page")
        add_link(_("Employees"), "organizations:employee-profile-list",
                 "fa-solid fa-user-tie", "employees_page")
        
    if user.is_superuser:
        add_link(_("User Invitations"), "accounts:user-invitation-list",
                 "fa-solid fa-envelope-circle-check", "invitation_page")
        add_link(_("Account Parameters"), "base:user-parameters",
                 "fa-solid fa-user-gear", "user_parameters_page")
        add_link(_("System Parameters"), "base:system-parameters",
                 "fa-solid fa-server", "system_parameters_page")

    return links


# ===================================================================
# SIDEBAR CONTEXT
# ===================================================================
def sidebar_context(request):
    user = request.user
    sidebar_links = []

    if user.is_authenticated:
        # Ensure profile exists
        profile = getattr(user, "profile", None)
        current_organization = getattr(
            profile, "current_organization", None) if profile else None

        sidebar_links = get_sidebar_links(user, current_organization)

    return {'sidebar_links': sidebar_links}
