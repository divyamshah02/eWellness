from django.contrib import admin
from django.contrib import messages

from .models import *


@admin.register(APIAccessToken)
class APIAccessTokenAdmin(admin.ModelAdmin):
    """Tokens are created here too. The raw token is shown once, right after saving."""

    list_display = ('name', 'kind', 'vendor', 'partner_name', 'token_prefix', 'active', 'expires_at',
                    'last_used_at', 'total_requests', 'created_at')
    search_fields = ('name', 'partner_name', 'token_prefix', 'vendor__name')
    list_filter = ('kind', 'active', 'created_at')
    raw_id_fields = ('vendor', 'created_by', 'revoked_by')
    readonly_fields = ('token_prefix', 'token_hash', 'last_used_at', 'last_used_ip', 'total_requests',
                       'revoked_at', 'revoked_by', 'created_by', 'created_at', 'updated_at')
    actions = ('revoke_selected',)

    def save_model(self, request, obj, form, change):
        if change:
            super().save_model(request, obj, form, change)
            return
        obj.created_by = request.user
        instance, raw = APIAccessToken.issue(
            kind=obj.kind, name=obj.name, vendor=obj.vendor, partner_name=obj.partner_name,
            scopes=obj.scopes, expires_at=obj.expires_at, rate_limit_per_minute=obj.rate_limit_per_minute,
            allowed_ips=obj.allowed_ips, auto_approve_override=obj.auto_approve_override,
            created_by=request.user, notes=obj.notes,
        )
        obj.pk = instance.pk
        obj.token_prefix = instance.token_prefix
        obj.token_hash = instance.token_hash
        messages.warning(request, f"Copy this token now, it will not be shown again: {raw}")

    @admin.action(description="Revoke selected tokens")
    def revoke_selected(self, request, queryset):
        for token in queryset:
            token.revoke(request.user)


class DataSyncItemInline(admin.TabularInline):
    model = DataSyncItem
    extra = 0
    raw_id_fields = ('vendor', 'service')
    can_delete = False
    readonly_fields = ('vendor', 'service', 'action', 'payload')


@admin.register(DataSyncBatch)
class DataSyncBatchAdmin(admin.ModelAdmin):
    list_display = ('batch_ref', 'channel', 'data_type', 'vendor', 'status', 'auto_approved',
                    'total_records', 'created_count', 'updated_count', 'failed_count', 'created_at')
    search_fields = ('batch_ref', 'vendor__name', 'token__name')
    list_filter = ('status', 'channel', 'data_type', 'auto_approved', 'created_at')
    raw_id_fields = ('token', 'vendor', 'submitted_by', 'reviewed_by')
    date_hierarchy = 'created_at'
    inlines = (DataSyncItemInline,)


@admin.register(APIRequestLog)
class APIRequestLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'token', 'method', 'path', 'status_code', 'ip_address', 'duration_ms')
    search_fields = ('path', 'token__name', 'ip_address')
    list_filter = ('method', 'status_code', 'created_at')
    date_hierarchy = 'created_at'
    raw_id_fields = ('token',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
