from django.contrib import admin
from .models import *


@admin.register(ServiceCategory)
class ServiceCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'is_bookable', 'display_order', 'active', 'created_at')
    list_editable = ('display_order', 'active')
    search_fields = ('name', 'code')
    list_filter = ('is_bookable', 'active')
    prepopulated_fields = {'code': ('name',)}


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'region', 'city', 'state', 'is_head_office', 'active')
    search_fields = ('name', 'code', 'city', 'region')
    list_filter = ('state', 'region', 'is_head_office', 'active')


@admin.register(PlatformSetting)
class PlatformSettingAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'auto_approve_vendor_data', 'auto_approve_partner_vendors',
                    'require_vendor_acceptance', 'payment_link_expiry_hours', 'updated_at')
    readonly_fields = ('updated_at', 'updated_by')
    fieldsets = (
        ('Vendor data approval', {'fields': ('auto_approve_vendor_data', 'auto_approve_partner_vendors')}),
        ('Appointments', {'fields': (
            'require_vendor_acceptance', 'allow_multiple_services_per_appointment',
            'allow_customer_reschedule', 'customer_reschedule_needs_vendor_approval', 'allow_vendor_reschedule',
            'vendor_reschedule_needs_customer_confirmation', 'reschedule_cutoff_enabled', 'reschedule_cutoff_hours',
            'max_reschedules_per_appointment', 'slot_hold_minutes')}),
        ('Cancellation and refunds', {'fields': (
            'allow_customer_cancellation', 'cancellation_cutoff_enabled', 'cancellation_cutoff_hours',
            'cancellation_charge_enabled', 'cancellation_charge_type', 'cancellation_charge_value',
            'no_show_refund_percent')}),
        ('Payment link', {'fields': ('payment_link_expiry_hours',)}),
        ('Login and registration', {'fields': (
            'allow_self_registration', 'require_verification_for_self_registered',
            'otp_expiry_minutes', 'otp_max_attempts', 'passcode_max_attempts', 'passcode_lock_minutes')}),
        ('Location discovery', {'fields': ('nearby_search_radius_km', 'max_search_radius_km')}),
        ('Pricing', {'fields': ('default_gst_rate',)}),
        ('Reports', {'fields': ('auto_release_reports',)}),
        ('Support contact', {'fields': ('support_phone', 'support_whatsapp', 'support_email')}),
        ('Audit', {'fields': ('updated_at', 'updated_by')}),
    )

    def has_add_permission(self, request):
        return not PlatformSetting.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'action', 'user', 'role', 'entity_type', 'entity_id', 'ip_address')
    search_fields = ('action', 'entity_id', 'description', 'user__contact_number')
    list_filter = ('action', 'role', 'entity_type', 'created_at')
    date_hierarchy = 'created_at'
    readonly_fields = [f.name for f in ActivityLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
