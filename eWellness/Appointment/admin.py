from django.contrib import admin

from .models import *


class AppointmentItemInline(admin.TabularInline):
    model = AppointmentItem
    extra = 0
    raw_id_fields = ('service',)


class StatusHistoryInline(admin.TabularInline):
    model = AppointmentStatusHistory
    extra = 0
    can_delete = False
    readonly_fields = ('from_status', 'to_status', 'changed_by', 'note', 'created_at')

    def has_add_permission(self, request, obj=None):
        return False


class RescheduleInline(admin.TabularInline):
    model = RescheduleRequest
    extra = 0
    raw_id_fields = ('requested_by',)


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ('reference_number', 'customer', 'vendor', 'service_category', 'scheduled_date', 'start_time',
                    'status', 'payment_status', 'visit_status', 'report_status', 'total_amount',
                    'booking_source', 'created_at')
    search_fields = ('reference_number', 'customer__contact_number', 'customer__first_name', 'customer__last_name',
                     'vendor__name', 'vendor__vendor_code', 'patient_name')
    list_filter = ('status', 'payment_status', 'visit_status', 'report_status', 'service_category',
                   'booking_source', 'scheduled_date', 'created_at')
    raw_id_fields = ('customer', 'vendor', 'branch', 'booked_by', 'visit_marked_by', 'cancelled_by', 'vendor_payout')
    readonly_fields = ('reference_number', 'created_at', 'updated_at')
    date_hierarchy = 'scheduled_date'
    inlines = (AppointmentItemInline, RescheduleInline, StatusHistoryInline)


@admin.register(VendorAvailability)
class VendorAvailabilityAdmin(admin.ModelAdmin):
    list_display = ('vendor', 'branch', 'service_category', 'weekday', 'start_time', 'end_time',
                    'slot_duration_minutes', 'capacity_per_slot', 'managed_by', 'active')
    search_fields = ('vendor__name',)
    list_filter = ('weekday', 'managed_by', 'service_category', 'active')
    raw_id_fields = ('vendor', 'branch')


@admin.register(SlotBlock)
class SlotBlockAdmin(admin.ModelAdmin):
    list_display = ('vendor', 'branch', 'date', 'start_time', 'end_time', 'reason', 'active')
    search_fields = ('vendor__name', 'reason')
    list_filter = ('date', 'active')
    raw_id_fields = ('vendor', 'branch', 'created_by')


@admin.register(RescheduleRequest)
class RescheduleRequestAdmin(admin.ModelAdmin):
    list_display = ('appointment', 'requested_by_role', 'old_date', 'new_date', 'status', 'created_at')
    search_fields = ('appointment__reference_number',)
    list_filter = ('status', 'requested_by_role', 'created_at')
    raw_id_fields = ('appointment', 'requested_by')
