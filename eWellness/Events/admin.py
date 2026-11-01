from django.contrib import admin

from .models import *


class EventExpenseInline(admin.TabularInline):
    model = EventExpense
    extra = 0
    raw_id_fields = ('vendor', 'vendor_payout', 'created_by')


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('event_code', 'title', 'event_type', 'mode', 'start_datetime', 'is_paid', 'price',
                    'capacity', 'status', 'active')
    search_fields = ('event_code', 'title', 'speaker_name', 'city')
    list_filter = ('status', 'event_type', 'mode', 'is_paid', 'start_datetime', 'active')
    raw_id_fields = ('vendor', 'created_by')
    filter_horizontal = ('branches',)
    readonly_fields = ('event_code', 'created_at', 'updated_at')
    date_hierarchy = 'start_datetime'
    inlines = (EventExpenseInline,)


@admin.register(EventRegistration)
class EventRegistrationAdmin(admin.ModelAdmin):
    list_display = ('registration_ref', 'event', 'customer', 'participants', 'status', 'payment_status',
                    'amount', 'created_at')
    search_fields = ('registration_ref', 'event__title', 'customer__contact_number', 'customer__first_name')
    list_filter = ('status', 'payment_status', 'event', 'created_at')
    raw_id_fields = ('event', 'customer', 'registered_by')


@admin.register(EventExpense)
class EventExpenseAdmin(admin.ModelAdmin):
    list_display = ('event', 'vendor', 'total_amount', 'vendor_invoice_number', 'status', 'created_at')
    search_fields = ('event__title', 'vendor__name', 'vendor_invoice_number')
    list_filter = ('status', 'created_at')
    raw_id_fields = ('event', 'vendor', 'vendor_payout', 'created_by')
