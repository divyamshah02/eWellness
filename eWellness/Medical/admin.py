from django.contrib import admin

from .models import *


class DocumentAccessLogInline(admin.TabularInline):
    model = DocumentAccessLog
    extra = 0
    can_delete = False
    readonly_fields = ('user', 'role', 'action', 'ip_address', 'created_at')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(MedicalDocument)
class MedicalDocumentAdmin(admin.ModelAdmin):
    list_display = ('appointment', 'customer', 'vendor', 'document_type', 'status', 'file_size',
                    'released_at', 'created_at')
    search_fields = ('appointment__reference_number', 'customer__contact_number', 'vendor__name', 'title')
    list_filter = ('document_type', 'status', 'created_at')
    raw_id_fields = ('appointment', 'customer', 'vendor', 'uploaded_by')
    readonly_fields = ('original_filename', 'content_type', 'file_size', 'created_at', 'updated_at')
    inlines = (DocumentAccessLogInline,)


@admin.register(DocumentAccessLog)
class DocumentAccessLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'document', 'user', 'role', 'action', 'ip_address')
    list_filter = ('action', 'role', 'created_at')
    search_fields = ('user__contact_number', 'document__appointment__reference_number')
    raw_id_fields = ('document', 'user')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
