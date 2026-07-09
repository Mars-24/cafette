"""Serializers pour les endpoints CRUD admin (8 modules de gestion utilisateurs)."""
from rest_framework import serializers

from cards.models import CardAccount
from organizations.models import (
    Family,
    ParentProfile,
    StudentProfile,
    Classroom,
    EmployeeProfile,
)
from staff.models import StaffProfile
from accounts.models import UserOrganizationRole


# ─── Familles ────────────────────────────────────────────────────────────────

class FamilyListSerializer(serializers.ModelSerializer):
    parents_count = serializers.SerializerMethodField()
    students_count = serializers.SerializerMethodField()

    class Meta:
        model = Family
        fields = [
            'id', 'name', 'is_active',
            'parents_count', 'students_count',
            'created_at',
        ]

    def get_parents_count(self, obj):
        return obj.parents.count()

    def get_students_count(self, obj):
        return obj.students.count()


class FamilyDetailSerializer(serializers.ModelSerializer):
    parents = serializers.SerializerMethodField()
    students = serializers.SerializerMethodField()

    class Meta:
        model = Family
        fields = [
            'id', 'name', 'is_active',
            'parents', 'students',
            'qr_code_token', 'created_at',
        ]
        read_only_fields = ['id', 'qr_code_token', 'created_at']

    def get_parents(self, obj):
        return [
            {
                'id': str(p.pk),
                'name': (
                    p.user.full_name()
                    if p.user and callable(getattr(p.user, 'full_name', None))
                    else (str(getattr(p.user, 'full_name', '—')) if p.user else '—')
                ),
            }
            for p in obj.parents.select_related('user').all()
        ]

    def get_students(self, obj):
        return [
            {
                'id': str(s.pk),
                'name': f"{s.card_account.holder_last_name} {s.card_account.holder_first_name}",
            }
            for s in obj.students.select_related('card_account').all()
        ]


# ─── Parents ─────────────────────────────────────────────────────────────────

class ParentProfileListSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    email = serializers.SerializerMethodField()
    children_count = serializers.SerializerMethodField()

    class Meta:
        model = ParentProfile
        fields = ['id', 'full_name', 'email', 'children_count', 'is_active']

    def get_full_name(self, obj):
        if not obj.user:
            return '—'
        full_name = getattr(obj.user, 'full_name', None)
        if callable(full_name):
            return full_name()
        return str(full_name) if full_name is not None else '—'

    def get_email(self, obj):
        return obj.user.email if obj.user else ''

    def get_children_count(self, obj):
        return obj.card_accounts.count()


class ParentProfileDetailSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    email = serializers.SerializerMethodField()
    phone_number = serializers.SerializerMethodField()
    children = serializers.SerializerMethodField()

    class Meta:
        model = ParentProfile
        fields = [
            'id', 'full_name', 'email', 'phone_number',
            'children', 'is_active',
        ]
        read_only_fields = ['id']

    def get_full_name(self, obj):
        if not obj.user:
            return '—'
        full_name = getattr(obj.user, 'full_name', None)
        if callable(full_name):
            return full_name()
        return str(full_name) if full_name is not None else '—'

    def get_email(self, obj):
        return obj.user.email if obj.user else ''

    def get_phone_number(self, obj):
        return str(obj.user.phone_number) if obj.user and obj.user.phone_number else ''

    def get_children(self, obj):
        return [
            {
                'id': str(c.pk),
                'card_number': c.card_number,
                'name': c.full_name,
                'balance': c.balance,
            }
            for c in obj.card_accounts.all()
        ]


# ─── Étudiants ───────────────────────────────────────────────────────────────

class StudentProfileListSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    card_number = serializers.CharField(source='card_account.card_number', read_only=True)
    card_account_number = serializers.CharField(source='card_account.card_number', read_only=True)
    classroom_name = serializers.CharField(source='classroom.name', default='', read_only=True)
    education_level = serializers.CharField(source='classroom.education_level', default='', read_only=True)

    class Meta:
        model = StudentProfile
        fields = [
            'id', 'full_name', 'card_number', 'card_account_number',
            'education_level', 'classroom_name',
            'student_id', 'is_active',
        ]

    def get_full_name(self, obj):
        return f"{obj.card_account.holder_last_name} {obj.card_account.holder_first_name}"


class StudentProfileDetailSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    card_number = serializers.CharField(source='card_account.card_number', read_only=True)
    card_account_number = serializers.CharField(source='card_account.card_number', read_only=True)
    balance = serializers.IntegerField(source='card_account.balance', read_only=True)
    classroom_name = serializers.CharField(source='classroom.name', default='', read_only=True)
    education_level = serializers.CharField(source='classroom.education_level', default='', read_only=True)

    class Meta:
        model = StudentProfile
        fields = [
            'id', 'full_name', 'card_number', 'card_account_number', 'balance',
            'education_level', 'classroom_name', 'classroom',
            'student_id',
            'parent_email_list', 'is_active',
        ]
        read_only_fields = ['id']

    def get_full_name(self, obj):
        return f"{obj.card_account.holder_last_name} {obj.card_account.holder_first_name}"


# ─── Salles de classe ────────────────────────────────────────────────────────

class ClassroomListSerializer(serializers.ModelSerializer):
    students_count = serializers.SerializerMethodField()

    class Meta:
        model = Classroom
        fields = [
            'id', 'name', 'education_level',
            'is_graduation_class', 'students_count',
        ]

    def get_students_count(self, obj):
        return obj.class_size


class ClassroomDetailSerializer(serializers.ModelSerializer):
    students_count = serializers.SerializerMethodField()
    students = serializers.SerializerMethodField()

    class Meta:
        model = Classroom
        fields = [
            'id', 'name', 'education_level',
            'description', 'note',
            'is_graduation_class',
            'students_count', 'students',
        ]
        read_only_fields = ['id']

    def get_students_count(self, obj):
        return obj.class_size

    def get_students(self, obj):
        return [
            {
                'id': str(s.pk),
                'name': f"{s.card_account.holder_last_name} {s.card_account.holder_first_name}",
                'student_id': s.student_id or '',
            }
            for s in obj.student_profiles.select_related('card_account').all()
        ]


# ─── Employés ────────────────────────────────────────────────────────────────

class EmployeeProfileListSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    card_number = serializers.CharField(source='card_account.card_number', read_only=True)
    card_account_number = serializers.CharField(source='card_account.card_number', read_only=True)

    class Meta:
        model = EmployeeProfile
        fields = [
            'id', 'full_name', 'card_number', 'card_account_number',
            'employee_id', 'department', 'is_active',
        ]

    def get_full_name(self, obj):
        return f"{obj.card_account.holder_last_name} {obj.card_account.holder_first_name}"


class EmployeeProfileDetailSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()
    card_number = serializers.CharField(source='card_account.card_number', read_only=True)
    card_account_number = serializers.CharField(source='card_account.card_number', read_only=True)
    balance = serializers.IntegerField(source='card_account.balance', read_only=True)

    class Meta:
        model = EmployeeProfile
        fields = [
            'id', 'full_name', 'card_number', 'card_account_number', 'balance',
            'employee_id', 'department', 'is_active',
        ]
        read_only_fields = ['id']

    def get_full_name(self, obj):
        return f"{obj.card_account.holder_last_name} {obj.card_account.holder_first_name}"


# ─── Cartes ──────────────────────────────────────────────────────────────────

class CardAccountAdminListSerializer(serializers.ModelSerializer):
    holder_full_name = serializers.SerializerMethodField()
    linked_parent_name = serializers.SerializerMethodField()
    user_id = serializers.UUIDField(source='user.id', read_only=True, allow_null=True)

    class Meta:
        model = CardAccount
        fields = [
            'id', 'card_number', 'status', 'holder_type',
            'holder_first_name', 'holder_last_name', 'holder_full_name',
            'holder_phone_number', 'balance', 'is_active', 'user_id',
            'qr_version', 'qr_rotated_at',
            'linked_parent_name', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'card_number', 'holder_full_name', 'balance',
            'linked_parent_name', 'created_at', 'updated_at',
        ]

    def get_holder_full_name(self, obj):
        first = obj.holder_first_name or ''
        last = obj.holder_last_name or ''
        return f"{last} {first}".strip()

    def get_linked_parent_name(self, obj):
        parent = obj.parents.select_related('user').first()
        if parent and parent.user:
            full_name = getattr(parent.user, 'full_name', None)
            if callable(full_name):
                return full_name()
            return str(full_name) if full_name is not None else None
        return None


class CardAccountAdminDetailSerializer(serializers.ModelSerializer):
    linked_parent_name = serializers.SerializerMethodField()
    card_file_url = serializers.SerializerMethodField()
    user_id = serializers.UUIDField(source='user.id', read_only=True, allow_null=True)

    class Meta:
        model = CardAccount
        fields = [
            'id', 'card_number', 'status', 'holder_type',
            'holder_first_name', 'holder_last_name', 'holder_phone_number',
            'balance', 'is_active', 'qr_hash', 'qr_version', 'qr_rotated_at',
            'linked_parent_name',
            'card_file_url', 'organization', 'deactivated_at',
            'deactivation_reason', 'created_at', 'updated_at',
            'user_id',
        ]
        read_only_fields = [
            'id', 'card_number', 'balance', 'qr_hash',
            'linked_parent_name', 'card_file_url', 'organization',
            'created_at', 'updated_at',
        ]

    def get_linked_parent_name(self, obj):
        parent = obj.parents.select_related('user').first()
        if parent and parent.user:
            full_name = getattr(parent.user, 'full_name', None)
            if callable(full_name):
                return full_name()
            return str(full_name) if full_name is not None else None
        return None

    def get_card_file_url(self, obj):
        if not obj.card_file:
            return None
        request = self.context.get('request') if hasattr(self, 'context') else None
        if request:
            return request.build_absolute_uri(obj.card_file.url)
        return obj.card_file.url


# ─── Staff (Vendeurs, Caissiers, Superviseurs) ──────────────────────────────

class StaffMemberListSerializer(serializers.ModelSerializer):
    """Serializer pour lister un membre du staff (vendeur, caissier ou superviseur)."""
    role = serializers.SerializerMethodField()
    user_id = serializers.SerializerMethodField()
    first_name = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    last_name = serializers.CharField(required=False, allow_blank=True, allow_null=True)

    class Meta:
        model = StaffProfile
        fields = [
            'id', 'user_id', 'full_name', 'first_name', 'last_name', 'email',
            'employee_id', 'role', 'is_active',
        ]

    def get_role(self, obj):
        role_obj = obj.current_role
        return role_obj.get_role_display() if role_obj else '—'

    def get_user_id(self, obj):
        return str(obj.user_id)


class StaffMemberDetailSerializer(serializers.ModelSerializer):
    """Serializer détaillé pour un membre du staff."""
    role = serializers.SerializerMethodField()
    organizations = serializers.SerializerMethodField()
    first_name = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    last_name = serializers.CharField(required=False, allow_blank=True, allow_null=True)

    class Meta:
        model = StaffProfile
        fields = [
            'id', 'full_name', 'first_name', 'last_name', 'email',
            'employee_id', 'notes',
            'role', 'organizations', 'is_active',
        ]
        read_only_fields = ['id']

    def get_role(self, obj):
        role_obj = obj.current_role
        return role_obj.get_role_display() if role_obj else '—'

    def get_organizations(self, obj):
        return [
            {'id': str(o.pk), 'name': o.name}
            for o in obj.organizations.all()
        ]

    def update(self, instance, validated_data):
        first_name = (validated_data.get('first_name') or '').strip()
        last_name = (validated_data.get('last_name') or '').strip()
        if instance.user_id:
            user = instance.user
            if first_name:
                user.first_name = first_name
            if last_name:
                user.last_name = last_name
            user.save(update_fields=['first_name', 'last_name'])
        if first_name:
            instance.first_name = first_name
        if last_name:
            instance.last_name = last_name
        return super().update(instance, validated_data)
