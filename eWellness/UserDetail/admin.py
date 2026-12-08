from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import *


class CustomerProfileInline(admin.StackedInline):
    model = CustomerProfile
    fk_name = 'user'
    extra = 0
    can_delete = False
    autocomplete_fields = ('branch',)
    raw_id_fields = ('created_by', 'verified_by')


class StaffProfileInline(admin.StackedInline):
    model = StaffProfile
    extra = 0
    can_delete = False
    filter_horizontal = ('assigned_branches',)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    ordering = ('-created_at',)
    list_display = ('user_id', 'contact_number', 'full_name', 'role', 'is_mobile_verified',
                    'is_active', 'is_staff', 'created_at')
    list_filter = ('role', 'is_active', 'is_mobile_verified', 'is_staff', 'created_at')
    search_fields = ('user_id', 'contact_number', 'first_name', 'last_name', 'email')
    readonly_fields = ('user_id', 'created_at', 'updated_at', 'last_login', 'passcode_set_at')
    inlines = (CustomerProfileInline, StaffProfileInline)

    fieldsets = (
        (None, {'fields': ('user_id', 'contact_number', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'email', 'profile_picture')}),
        ('Role', {'fields': ('role', 'is_mobile_verified')}),
        ('Passcode', {'fields': ('passcode_set_at', 'passcode_failed_attempts', 'passcode_locked_until')}),
        ('Device', {'fields': ('device_id',)}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Important dates', {'fields': ('last_login', 'last_login_ip', 'created_at', 'updated_at')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('contact_number', 'first_name', 'last_name', 'role', 'password1', 'password2'),
        }),
    )

    def full_name(self, obj):
        return obj.full_name
    full_name.short_description = 'Name'


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'customer_id', 'employee_id', 'policy_number', 'registration_source',
                    'is_verified', 'profile_completed', 'branch', 'created_at')
    search_fields = ('user__contact_number', 'user__first_name', 'user__last_name', 'user__email',
                     'customer_id', 'employee_id', 'policy_number')
    list_filter = ('registration_source', 'is_verified', 'profile_completed', 'gender', 'branch', 'state', 'created_at')
    raw_id_fields = ('user', 'created_by', 'verified_by')
    date_hierarchy = 'created_at'


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'staff_role', 'employee_code', 'designation', 'branch',
                    'restrict_to_assigned_branches', 'active')
    search_fields = ('user__contact_number', 'user__first_name', 'user__last_name', 'employee_code')
    list_filter = ('staff_role', 'branch', 'restrict_to_assigned_branches', 'active')
    raw_id_fields = ('user',)
    filter_horizontal = ('assigned_branches',)


@admin.register(OTPVerification)
class OTPVerificationAdmin(admin.ModelAdmin):
    list_display = ('mobile', 'otp', 'purpose', 'is_verified', 'attempt_count', 'created_at', 'expires_at')
    search_fields = ('mobile',)
    list_filter = ('purpose', 'is_verified', 'created_at')
    date_hierarchy = 'created_at'


@admin.register(LoginHistory)
class LoginHistoryAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'mobile', 'user', 'method', 'success', 'failure_reason', 'ip_address')
    search_fields = ('mobile', 'user__contact_number', 'ip_address')
    list_filter = ('method', 'success', 'created_at')
    date_hierarchy = 'created_at'
    readonly_fields = [f.name for f in LoginHistory._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
