from django.contrib import admin

from .models import *


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'notification_type', 'title', 'is_read', 'created_at')
    search_fields = ('user__contact_number', 'title', 'body')
    list_filter = ('notification_type', 'is_read', 'created_at')
    raw_id_fields = ('user',)


@admin.register(NotificationDelivery)
class NotificationDeliveryAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'channel', 'recipient', 'template', 'status', 'attempts')
    search_fields = ('recipient', 'template', 'provider_message_id')
    list_filter = ('channel', 'status', 'created_at')
    raw_id_fields = ('notification', 'user')


@admin.register(DeviceToken)
class DeviceTokenAdmin(admin.ModelAdmin):
    list_display = ('user', 'platform', 'last_seen_at', 'active')
    list_filter = ('platform', 'active')
    search_fields = ('user__contact_number',)
    raw_id_fields = ('user',)


class SupportMessageInline(admin.TabularInline):
    model = SupportMessage
    extra = 0
    raw_id_fields = ('author',)


@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ('ticket_ref', 'user', 'category', 'subject', 'status', 'assigned_to', 'created_at')
    search_fields = ('ticket_ref', 'subject', 'user__contact_number', 'appointment__reference_number')
    list_filter = ('status', 'category', 'created_at')
    raw_id_fields = ('user', 'appointment', 'assigned_to')
    inlines = (SupportMessageInline,)
