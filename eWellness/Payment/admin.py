from django.contrib import admin

from .models import *


@admin.register(PaymentLink)
class PaymentLinkAdmin(admin.ModelAdmin):
    list_display = ('token_short', 'customer', 'purpose', 'amount', 'status', 'expires_at',
                    'open_count', 'created_by', 'created_at')
    search_fields = ('token', 'customer__contact_number', 'appointment__reference_number')
    list_filter = ('status', 'purpose', 'expires_at', 'created_at')
    raw_id_fields = ('customer', 'appointment', 'event_registration', 'created_by')
    readonly_fields = ('token', 'first_opened_at', 'open_count', 'paid_at', 'created_at', 'updated_at')

    def token_short(self, obj):
        return f"{obj.token[:10]}..."
    token_short.short_description = 'Token'


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('payment_ref', 'customer', 'purpose', 'amount', 'status', 'method',
                    'razorpay_payment_id', 'paid_at', 'created_at')
    search_fields = ('payment_ref', 'razorpay_order_id', 'razorpay_payment_id',
                     'customer__contact_number', 'appointment__reference_number')
    list_filter = ('status', 'purpose', 'method', 'created_at')
    raw_id_fields = ('customer', 'appointment', 'event_registration', 'payment_link')
    readonly_fields = ('payment_ref', 'created_at', 'updated_at')
    date_hierarchy = 'created_at'


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ('refund_ref', 'payment', 'amount', 'status', 'reason', 'processed_at', 'created_at')
    search_fields = ('refund_ref', 'payment__payment_ref', 'razorpay_refund_id')
    list_filter = ('status', 'created_at')
    raw_id_fields = ('payment', 'appointment', 'initiated_by')


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = ('event_id', 'event_type', 'processed', 'received_at')
    search_fields = ('event_id', 'event_type')
    list_filter = ('processed', 'event_type', 'received_at')
