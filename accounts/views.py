from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth import update_session_auth_hash
from .utils import export_invitations_to_excel
from uuid import UUID
from django.utils.timezone import now
from .models import UserInvitation, CustomUser
from .forms import CreateUserForm
from django.urls import reverse
from django.utils.translation import gettext as _
from django.shortcuts import render, redirect, get_object_or_404
from collections import Counter
from cafette.context import set_current_organization
from django.conf import settings
import smtplib
import uuid
from django.core.exceptions import PermissionDenied
import random
from django.template.loader import render_to_string
from django.core.mail import EmailMultiAlternatives
from django.utils.html import strip_tags
from django.views import View
from base.views import BaseDetailView, BaseListView, BaseModelView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils.translation import gettext_lazy as _
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, UpdateView, DetailView
from django.apps import apps
from django.views.decorators.http import require_http_methods
from django.db.models import Count
from django.http import Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.db.models import Sum
from django.views.decorators.csrf import csrf_protect
from base.models import *
from base.views import BaseListView
from .forms import *
from .models import *

#  ------------------------------------
# User model import
#  ------------------------------------
from django.contrib.auth import get_user_model
User = get_user_model()

# P@ss1234


# Validate token as UUID before querying
def is_valid_uuid(val):
    try:
        uuid.UUID(str(val))
        return True
    except (ValueError, TypeError):
        return False


# ------------------------------------------------- Auth views -------------------------------------------------
@csrf_protect
def signupView(request):
    # Redirect logged-in users
    if request.user.is_authenticated:
        return redirect('base:home')

    referer = request.META.get('HTTP_REFERER', reverse('accounts:login'))
    token = request.GET.get('token') or request.POST.get('token')

    # --- Require token ---
    if not token or not is_valid_uuid(token):
        messages.error(request, _("Signup is by invitation only."))
        return redirect(referer)

    # Fetch invitation
    invitation = UserInvitation.objects.filter(
        token=token, used_at__isnull=True).first()
    if not invitation:
        messages.error(request, _("Invalid or expired invitation token."))
        return redirect(referer)

    if timezone.now() > invitation.expires_at:
        messages.error(request, _("Your invitation has expired."))
        return redirect(referer)

    # Prevent duplicate signups
    existing_user = CustomUser.objects.filter(
        email=invitation.receiver_email).first()
    if existing_user:
        messages.success(request, _(
            "Your platform access has already been created. Please log in."))
        return redirect('accounts:login')

    form = CreateUserForm(request.POST or None)

    if request.method == 'POST':
        if form.is_valid():
            user = form.save(commit=False)
            user.save()

            # Mark invitation as used
            invitation.receiver = user
            invitation.used_at = now()
            invitation.save()

            messages.success(request, _(
                "Account created successfully. Please log in."))
            return redirect('accounts:login')

        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{field}: {error}")

    context = {
        "active_page": "signup_page",
        "title": 'Signup',
        'form': form,
        'token': token,
        'invitation_email': invitation.receiver_email,
    }

    return render(request, 'accounts/signup.html', context)


@csrf_protect
def loginView(request):
    if request.user.is_authenticated:
        return redirect('base:home')

    if request.method == 'POST':
        email_or_phone_number = request.POST.get('email_or_phone_number')
        password = request.POST.get('password')

        user = authenticate(
            request,
            email_or_phone_number=email_or_phone_number,
            password=password
        )
        
        # BLOCK ARCHIVED USERS
        if user is not None and user.is_archived:
            messages.error(
                request,
                _("This account has been deactivated. Please contact support via email on escaleafricaine@gmail.com")
            )
            return render(request, 'accounts/login.html', {
                "active_page": "login_page",
                "title": 'accounts:Login'
            })

        if user:
            used_unique_identifier = user.unique_identifier == email_or_phone_number

            if used_unique_identifier and not user.has_changed_password:
                login(request, user)

                user.is_online = True

                # ✅ SET first_login if not set
                if user.first_login is None:
                    user.first_login = now()

                user.save(update_fields=["is_online", "first_login"])

                return redirect('accounts:change-password')

            # ✅ Normal login
            login(request, user)

            user.is_online = True

            # ✅ SET first_login ONLY ONCE
            if user.first_login is None:
                user.first_login = now()

            user.save(update_fields=["is_online", "first_login"])

            next_url = request.GET.get('next')

            # ⚠️ This check is actually wrong (explained below)
            if user.last_login is not None:
                messages.success(request, f"{_('Hello! Welcome back')}, {user.first_name}.")
            else:
                messages.success(request, f"{_('Hello! Welcome')}, {user.first_name}.")

            if next_url and url_has_allowed_host_and_scheme(
                url=next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect('base:home')

        else:
            messages.error(request, _('Invalid credentials. Please try again.'))

    return render(request, 'accounts/login.html', {
        "active_page": "login_page",
        "title": 'accounts:Login'
    })


@login_required
def change_password(request):
    user = request.user

    if request.method == "POST":
        form = SetPasswordForm(user, request.POST)
        if form.is_valid():
            form.save()
            user.has_changed_password= True
            user.save()

            # keep user logged in
            update_session_auth_hash(request, user)

            messages.success(request, _("Password changed successfully."))
            return redirect("base:home")
        else:
            messages.error(request, _("Please fix the errors below."))
    else:
        form = SetPasswordForm(user)

    return render(request, "accounts/change_password.html", {
        "form": form,
        "title": _("Change Password")
    })


class VerifyOtpView(View):
    template_name = 'accounts/otp-verify.html'

    def get(self, request):
        if request.user.is_authenticated:
            return redirect('home')

        if 'pending_user_id' not in request.session:
            messages.warning(request, _(
                "Session expired. Please login again."))
            return redirect('accounts:login')

        return render(request, self.template_name)

    def post(self, request):
        otp_input = request.POST.get('otp')
        session_otp = request.session.get('otp_code')
        user_id = request.session.get('pending_user_id')

        if not all([otp_input, session_otp, user_id]):
            messages.error(request, _(
                "Session expired or invalid. Please login again."))
            return redirect('accounts:login')

        if otp_input == session_otp:
            try:
                user = User.objects.get(id=user_id)
            except User.DoesNotExist:
                messages.error(request, _("User not found."))
                return redirect('accounts:login')

            # ✅ Login the user
            login(request, user)

            # ✅ Clear session OTP data
            request.session.pop('otp_code', None)
            request.session.pop('pending_user_id', None)

            messages.success(request, _("Successfully logged in."))
            return redirect('home')

        messages.error(request, _("Invalid OTP. Please try again."))
        return render(request, self.template_name)


class ResendOtpView(View):
    def post(self, request):
        user_id = request.session.get('pending_user_id')
        if not user_id:
            messages.error(request, _("Session expired. Please login again."))
            return redirect('accounts:login')

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            messages.error(request, _("User not found."))
            return redirect('accounts:login')

        # Generate new OTP and update session
        otp_code = f'{random.randint(0, 999999):06d}'
        request.session['otp_code'] = otp_code

        # Send OTP email
        send_otp_email(user, otp_code)

        messages.success(request, _("A new verification code has been sent."))
        return redirect('accounts:otp-verify')


def send_otp_email(user, otp_code):
    subject = _("Your Login Verification Code")
    context = {'otp_code': otp_code}
    html = render_to_string("emails/otp.html", context)
    text = strip_tags(html)

    email = EmailMultiAlternatives(subject, text, to=[user.email])
    email.attach_alternative(html, "text/html")
    email.send()


@login_required(login_url='accounts:login')
def logoutUser(request):
    user = request.user
    logout(request)
    user.is_online = False
    user.last_logout = timezone.now()
    user.save()
    return redirect('accounts:login')


class ArchiveAccountView(LoginRequiredMixin, View):
    """
    Secure account archiving view.
    Requires:
    - POST request
    - ARCHIVE confirmation
    - Password re-verification
    """

    def get(self, request):
        return render(request, "accounts/archive.html")

    def post(self, request):
        user = request.user

        # Prevent already archived accounts
        if user.is_archived:
            messages.error(request, _("Account is already archived."))
            return redirect("accounts:profile")

        confirm = request.POST.get("confirm")
        password = request.POST.get("password")

        # Step 1: Confirmation keyword
        if confirm != "ARCHIVE":
            messages.error(request, _("You must type ARCHIVE to confirm."))
            return redirect("accounts:archive-account")

        # Step 2: Re-authenticate user (VERY IMPORTANT)
        if not password:
            messages.error(request, _("Password confirmation is required."))
            return redirect("accounts:archive-account")

        authenticated_user = authenticate(
            request,
            username=user.get_username(),
            password=password
        )

        if authenticated_user is None:
            messages.error(request, _("Incorrect password."))
            return redirect("accounts:archive-account")

        # Step 3: Archive safely
        user.is_archived = True
        user.is_active = False
        user.save(update_fields=["is_archived", "is_active"])

        # Step 4: Logout
        logout(request)

        messages.info(
            request,
            _("Your account has been archived successfully.")
        )

        return redirect("accounts:login")


# -------------------------------------------------------------------------
# Custom Users
# -------------------------------------------------------------------------
@login_required(login_url='accounts:login')
def user_preview(request, pk):
    user = request.user
    curr_obj = get_object_or_404(CustomUser, id=pk)
    is_self = True if user == curr_obj else False

    context = {
        "active_page": "user_page",
        'title': 'user',
        'curr_obj': curr_obj,
        'is_self': is_self,
    }
    return render(request, 'accounts/user/_preview.html', context)


@login_required(login_url='accounts:login')
def update_profile(request, pk):
    user = get_object_or_404(CustomUser, pk=pk)

    if request.user != user:
        return HttpResponseForbidden("Vous n'avez pas l'autorisation de modifier ce profil.")

    profile = get_object_or_404(Profile, user=user)

    if request.method == 'POST':
        form = UserProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(
                request, 'Votre profil a été mis à jour avec succès.')
            return redirect('accounts:user-detail', pk=profile.user.id)
    else:
        form = UserProfileForm(instance=profile)

    context = {
        'form': form,
        'user': user,
        'title': 'Edit mon profil',
        'subtitle': 'Mise à jour de votre profil'
    }
    return render(request, 'accounts/user/profile_form.html', context)


class CustomUserListView(BaseListView):
    model = CustomUser
    template_name = 'generic/index.html'
    context_object_name = 'objects'
    active_page = 'users_page'

    title = _("Users")
    subtitle = _("Manage platform users")

    header_paragraph = _(
        "Manage and oversee users on the platform. "
        "You can view users by role, update their profiles, "
        "and control access to organizations."
    )

    # UI configuration for roles
    ROLE_UI = {
        "cardholder": {"icon": "fa-id-card", "color": "teal"},
        "parent": {"icon": "fa-user-shield", "color": "purple"},
        "cashier": {"icon": "fa-cash-register", "color": "green"},
        "vendor": {"icon": "fa-store", "color": "amber"},
        "supervisor": {"icon": "fa-user-tie", "color": "blue"},
        "admin": {"icon": "fa-user-gear", "color": "red"},
    }

    ROLE_NAMES = {
        "cardholder": _("Cardholders"),
        "parent": _("Parents"),
        "cashier": _("Cashiers"),
        "vendor": _("Vendors"),
        "supervisor": _("Supervisors"),
        "admin": _("Administrators"),
    }

    # 🔥 CENTRALIZED ROLE FILTER LOGIC
    def get_users_by_role(self, role):
        if role == "admin":
            return CustomUser.objects.filter(
                Q(organization_roles__role="admin") |
                Q(is_platform_admin=True)
            ).distinct()

        return CustomUser.objects.filter(
            organization_roles__role=role
        ).distinct()

    # ✅ QUERYSET FILTERING
    def get_queryset(self):
        queryset = super().get_queryset()

        role = self.request.GET.get('group')

        if role:
            queryset = self.get_users_by_role(role)

        return queryset

    # ✅ CONTEXT
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context['object_crud_link'] = "accounts:user-create"

        selected_group = self.request.GET.get('group', '')
        context['selected_group'] = selected_group

        # Dynamic title/subtitle
        if selected_group and selected_group in self.ROLE_NAMES:
            role_label = self.ROLE_NAMES[selected_group]

            context['title'] = _("Users — %(role)s") % {
                "role": role_label
            }

            context['subtitle'] = _(
                "Manage users with the %(role)s role"
            ) % {
                "role": role_label
            }

            context['active_page'] = f"{selected_group}_users_page"

        # ✅ ROLE COUNTS (clean + accurate)
        data_groups = []

        for role_key, label in self.ROLE_NAMES.items():
            count = self.get_users_by_role(role_key).count()

            ui = self.ROLE_UI.get(role_key, {})

            data_groups.append(
                (
                    label,
                    count,
                    ui.get("icon", "fa-user"),
                    ui.get("color", "gray"),
                )
            )

        context['data_groups'] = data_groups

        return context

    def get_search_fields(self):
        return [
            'username',
            'first_name',
            'last_name',
            'email',
            'phone_number',
        ]


class CustomUserDetailView(LoginRequiredMixin, DetailView):
    model = CustomUser
    template_name = 'accounts/user/detail.html'
    # This will give you access to `curr_obj` in the template
    context_object_name = 'curr_obj'

    def get_object(self):
        # Override the get_object method to customize how the object is fetched
        obj = super().get_object()  # Get the default object
        # Ensure the object is only accessible if the user is either viewing their own profile or an admin
        if self.request.user != obj and not self.request.user.is_staff:
            raise PermissionDenied("You are not allowed to view this profile.")
        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        curr_obj = self.get_object()
        user = self.request.user
        is_self = user == curr_obj

        # Load related models (safe fallback)
        profile = getattr(curr_obj, 'profile', None)
        teacher_profile = getattr(curr_obj, 'teacher_profile', None)
        student_profile = getattr(curr_obj, 'student_profile', None)
        organization_admin_profile = getattr(
            curr_obj, 'organization_admin_profile', None)
        platform_admin_profile = getattr(
            curr_obj, 'platform_admin_profile', None)

        # Add context data
        context.update({
            "active_page": "user_page",
            'title': 'user',
            'is_self': is_self,
            'profile': profile,
            'teacher_profile': teacher_profile,
            'student_profile': student_profile,
            'organization_admin_profile': organization_admin_profile,
            'platform_admin_profile': platform_admin_profile,
            'title': _("User Detail Page"),
            'subtitle': _("View user's detail on the platform"),
        })

        return context


class CustomUserCreateView(BaseModelView, CreateView):
    model = CustomUser
    fields = ['first_name', 'last_name', 'email', 'password', 'groups', ]
    success_url = reverse_lazy('accounts:user-list')
    title = _("Add a new user account")
    subtitle = _("Fill the form to add a new user account")

    def form_valid(self, form):
        user = form.save(commit=False)
        user.set_password(form.cleaned_data["password"])
        user.save()
        form.save_m2m()  # important for groups
        return super().form_valid(form)


class CustomUserUpdateView(BaseModelView, UpdateView):
    model = CustomUser
    fields = ['first_name', 'last_name', 'email', 'username', 'groups',]
    title = _("Edit a user account")
    subtitle = _("Update the user account info")


class ProfileUpdateView(BaseModelView, UpdateView):
    model = Profile
    fields = ['gender', 'bio', 'image',]
    title = _("Edit User Profile")
    subtitle = _("Update the user profile info")


# -------------------------------------------------------------------------
# User Invitations
# -------------------------------------------------------------------------
class UserInvitationListView(BaseListView):
    model = UserInvitation
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'invitation_page'
    title = _("User Invitations")
    subtitle = _("Manage user invitations")
    object_crud_link = 'accounts:user-invitation-create'
    header_paragraph = """ Manage and oversee staff user invitations directly from the platform. 
    Whether you’re adding new invitations, updating user profiles, or assigning roles and permissions, 
    the platform offers an intuitive interface for seamless invitation management"""

    def get_search_fields(self):
        return ['receiver_email', 'role']

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        invitations = self.get_queryset()

        ROLE_INFO = {
            # 'super_admin': {
            #     'label': _("Super Admins"),
            #     'icon': "fa-shield-halved",
            #     'color': "emerald",   # authoritative but not harsh
            # },
            'admin': {
                'label': _("Admins"),
                'icon': "fa-user-gear",
                'color': "red",       # strong responsibility
            },
            'supervisor': {
                'label': _("Supervisors"),
                'icon': "fa-eye",
                'color': "blue",      # oversight
            },
            'cashier': {
                'label': _("Cashiers"),
                'icon': "fa-cash-register",
                'color': "teal",      # transactional / calm
            },
            'vendor': {
                'label': _("Vendors"),
                'icon': "fa-store",
                'color': "purple",    # external partner
            },
            'parent': {
                'label': _("Parents"),
                'icon': "fa-user-shield",
                'color': "pink",    # external partner
            },
            'cardholder': {
                'label': _("Card Holders"),
                'icon': "fa-credit-card",
                'color': "lime",    # external partner
            },
            # 'tester': {
            #     'label': _("Testers"),
            #     'icon': "fa-microscope",
            #     'color': "orange",    # external partner
            # },
        }

        data_groups = []

        for role, info in ROLE_INFO.items():
            role_invs = invitations.filter(role=role)

            total_sent = role_invs.count()
            responded = sum(1 for inv in role_invs if inv.used_at is not None)
            expired = sum(1 for inv in role_invs if now() > inv.expires_at)
            unanswered = total_sent - responded - expired

            group_data = [
                {"name": _("Total Sent"), "count": total_sent},
                {"name": _("Responded"), "count": responded},
                {"name": _("Unanswered"), "count": unanswered},
                {"name": _("Expired"), "count": expired},
            ]

            data_groups.append((
                info["label"],
                group_data,
                info["icon"],
                info["color"],
            ))

        context["data_groups"] = data_groups
        context["model_detail_url"] = None
        context["model_update_url"] = None
        return context


class UserInvitationCreateView(BaseModelView, CreateView):
    model = UserInvitation
    fields = ['receiver_email', 'role', 'organization']
    success_url = reverse_lazy('accounts:user-invitation-list')
    title = _("Create a new admin invitation")
    subtitle = _("Fill out the form to invite a new user as an admin")

    def form_valid(self, form):
        # Assign sender before saving
        form.instance.sender = self.request.user

        # Normalize email to lowercase
        form.instance.receiver_email = form.instance.receiver_email.lower()

        # Get organization selected in the form
        selected_orgs = form.cleaned_data.get("organization", [])

        # Prevent duplicate invitation in selected orgs
        if UserInvitation.objects.filter(
            receiver_email__iexact=form.instance.receiver_email,
            organization__in=selected_orgs
        ).exists():
            messages.error(
                self.request,
                _("An invitation for this email already exists in the selected organization.")
            )
            return self.form_invalid(form)

        return super().form_valid(form)

    def form_invalid(self, form):
        print("=== FORM INVALID CHECK ===")
        print("Form errors:", form.errors)
        print("Form cleaned_data:", getattr(form, 'cleaned_data', None))
        return super().form_invalid(form)


def export_invitations_view(request):

    workbook = export_invitations_to_excel()

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    response["Content-Disposition"] = "attachment; filename=invitations.xlsx"

    workbook.save(response)

    return response


def send_test_email():
    try:
        # Connect to the Outlook SMTP server
        server = smtplib.SMTP(settings.EMAIL_HOST, settings.EMAIL_PORT)
        server.starttls()  # Start TLS encryption
        # Login with your email and app password
        server.login(settings.DEFAULT_FROM_EMAIL, settings.EMAIL_HOST_PASSWORD)

        # Send a test email
        server.sendmail(
            from_addr=settings.DEFAULT_FROM_EMAIL,
            to_addrs=settings.TEST_RECIPIENT_EMAIL,  # Replace with a valid recipient email
            msg="Subject: Test Email\n\nThis is a test email."
        )
        print("Test email sent successfully.")
        server.quit()  # Close the connection
    except Exception as e:
        print(f"Error: {e}")


# -------------------------------------------------------------------------
# User Parameters
# -------------------------------------------------------------------------
@login_required(login_url='accounts:login')
def user_parameters(request):
    user = request.user
    header_paragraph = """"""
    context = {
        "active_page": "user_parameters_page",
        "title": _("Platform User Parameters Page"),
        "subtitle": _("Manage the platform's user parameters"),
        "header_paragraph": header_paragraph,
        "model_icon": 'fa-solid fa-user-gear',

    }

    return render(request, 'accounts/parameters/index.html', context)


@login_required(login_url='accounts:login')
def user_analytics(request):
    now = timezone.now()
    last_30_days = now - timedelta(days=30)
    last_7_days = now - timedelta(days=7)
    last_24h = now - timedelta(hours=24)

    users = CustomUser.objects.all()

    # --------------------------
    # BASIC USER COUNTS
    # --------------------------
    total_users = users.count()
    active_users = users.filter(is_active=True).count()
    staff_users = users.filter(is_staff=True).count()
    online_users = users.filter(is_online=True).count()
    offline_users = users.filter(is_online=False).count()

    # --------------------------
    # LOGIN STATISTICS
    # --------------------------
    logins_last_24h = users.filter(last_login__gte=last_24h).count()
    logins_last_7d = users.filter(last_login__gte=last_7_days).count()
    logins_last_30d = users.filter(last_login__gte=last_30_days).count()

    # Login timeline for graph
    login_timeline_labels = []
    login_timeline_values = []

    for i in range(30):
        day = now - timedelta(days=i)
        login_timeline_labels.append(day.strftime("%b %d"))
        login_timeline_values.append(
            users.filter(last_login__date=day.date()).count()
        )

    login_timeline_labels.reverse()
    login_timeline_values.reverse()

    # --------------------------
    # LOGOUT STATISTICS
    # --------------------------
    logouts_last_24h = users.filter(last_logout__gte=last_24h).count()
    logouts_last_7d = users.filter(last_logout__gte=last_7_days).count()
    logouts_last_30d = users.filter(last_logout__gte=last_30_days).count()

    # Login timeline for graph
    logout_timeline_labels = []
    logout_timeline_values = []

    for i in range(30):
        day = now - timedelta(days=i)
        logout_timeline_labels.append(day.strftime("%b %d"))
        logout_timeline_values.append(
            users.filter(last_logout__date=day.date()).count()
        )

    logout_timeline_labels.reverse()
    logout_timeline_values.reverse()

    # --------------------------
    # 24-HOUR LOGIN / LOGOUT VOLUME (HOURLY)
    # --------------------------

    hourly_labels = []
    hourly_logins = []
    hourly_logouts = []

    for i in range(24):
        hour_start = now - timedelta(hours=23 - i)
        hour_end = hour_start + timedelta(hours=1)

        hourly_labels.append(hour_start.strftime("%H:%M"))

        hourly_logins.append(
            users.filter(
                last_login__gte=hour_start,
                last_login__lt=hour_end
            ).count()
        )

        hourly_logouts.append(
            users.filter(
                last_logout__gte=hour_start,
                last_logout__lt=hour_end
            ).count()
        )

    # --------------------------
    # GENDER DISTRIBUTION
    # --------------------------
    gender_counts = {
        "male": Profile.objects.filter(gender="male").count(),
        "female": Profile.objects.filter(gender="female").count(),
        "unknown": Profile.objects.filter(gender__isnull=True).count()
    }

    # --------------------------
    # USER TYPE DISTRIBUTION
    # --------------------------
    # user_type_counter = Counter(user.role)
    # user_type_labels = list(user_type_counter.keys())
    # user_type_values = list(user_type_counter.values())

    # --------------------------
    # Organization DISTRIBUTION
    # --------------------------
    organization_names = Profile.objects.filter(
        current_organization__isnull=False
    ).values_list("current_organization__name", flat=True)

    organization_counter = Counter(organization_names)
    organization_labels = list(organization_counter.keys())
    organization_values = list(organization_counter.values())

    # --------------------------
    # PACKAGE DATA
    # --------------------------
    context = {
        "total_users": total_users,
        "active_users": active_users,
        "staff_users": staff_users,
        "online_users": online_users,
        "offline_users": offline_users,

        "logins": {
            "last_24h": logins_last_24h,
            "last_7d": logins_last_7d,
            "last_30d": logins_last_30d,
            "timeline_labels": login_timeline_labels,
            "timeline_data": login_timeline_values,
        },

        "logouts": {
            "last_24h": logouts_last_24h,
            "last_7d": logouts_last_7d,
            "last_30d": logouts_last_30d,
            "timeline_labels": logout_timeline_labels,
            "timeline_data": logout_timeline_values,
        },

        "activity_24h": {
            "labels": hourly_labels,
            "logins": hourly_logins,
            "logouts": hourly_logouts,
        },

        "gender": gender_counts,

        # "user_types": user_type_counter,
        # "user_type_labels": user_type_labels,
        # "user_type_values": user_type_values,

        "organizations": organization_counter,
        "organization_labels": organization_labels,
        "organization_values": organization_values,

        "model_icon": "fa-solid fa-chart-line",
        "title": _("Platform User Analytics"),
        "subtitle": _("Platform User Analytics"),
        "header_paragraph": _("Platform User Analytics"),
    }

    return render(request, "accounts/user/analytics.html", context)


# -------------------------------------------------------------------------
# Permission
# -------------------------------------------------------------------------
class PermissionListView(BaseListView):
    model = PermissionProxy
    template_name = 'generic/index.html'
    partial_parent_directory = 'generic'
    context_object_name = 'objects'
    active_page = 'user_parameters_page'
    title = _("User Permissions Page")
    subtitle = _("View and manage user permissions here")

    def get_search_fields(self):
        return ['name', 'codename',]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['model_icon'] = 'fa-solid fa-id-badge'
        context['pagination_url'] = 'accounts:user-permission-list'
        context['pagination_target'] = 'user-permission-list'
        context['model_container'] = 'user-permission-list'
        context["model_list_url"] = 'accounts:user-permission-list'
        context["object_crud_link"] = None
        context["model_update_url"] = None
        context["model_detail_url"] = None
        context["can_be_deleted"] = False
        return context


class PermissionUpdateView(BaseModelView, UpdateView):
    model = PermissionProxy
    fields = ['name', 'codename']
    success_url = reverse_lazy('accounts:grading-system-list')
    title = _("Edit User Permission")
    subtitle = _("Update the permission details")
