from django.contrib import admin
from django.utils import timezone

from .models import *


@admin.register(TestCategory)
class TestCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'service_category', 'slug', 'display_order', 'active')
    list_editable = ('display_order', 'active')
    search_fields = ('name', 'slug')
    list_filter = ('service_category', 'active')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(MasterTest)
class MasterTestAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'category', 'sample_type', 'fasting_required', 'active')
    search_fields = ('name', 'code')
    list_filter = ('category', 'fasting_required', 'active')


class PriceHistoryInline(admin.TabularInline):
    model = VendorServicePriceHistory
    extra = 0
    can_delete = False
    readonly_fields = ('old_vendor_price', 'new_vendor_price', 'old_customer_price',
                       'new_customer_price', 'changed_by', 'reason', 'created_at')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(VendorService)
class VendorServiceAdmin(admin.ModelAdmin):
    list_display = ('name', 'vendor', 'service_category', 'service_type', 'vendor_price', 'customer_price',
                    'gst_percent', 'status', 'submitted_via', 'active', 'updated_at')
    search_fields = ('name', 'code', 'external_id', 'vendor__name', 'vendor__vendor_code')
    list_filter = ('status', 'service_category', 'service_type', 'submitted_via', 'category',
                   'fasting_required', 'home_collection_available', 'is_featured', 'active', 'created_at')
    raw_id_fields = ('vendor', 'branch', 'master_test', 'reviewed_by')
    readonly_fields = ('created_at', 'updated_at', 'pending_changes_at')
    inlines = (PriceHistoryInline,)
    actions = ('approve_selected', 'reject_selected')

    @admin.action(description="Approve selected services")
    def approve_selected(self, request, queryset):
        for service in queryset:
            if service.pending_changes:
                service.apply_pending_changes(request.user)
            else:
                service.status = VendorService.STATUS_APPROVED
                service.reviewed_by = request.user
                service.reviewed_at = timezone.now()
                service.save()

    @admin.action(description="Reject selected services")
    def reject_selected(self, request, queryset):
        queryset.update(status=VendorService.STATUS_REJECTED, reviewed_by=request.user, reviewed_at=timezone.now())


@admin.register(VendorServicePriceHistory)
class VendorServicePriceHistoryAdmin(admin.ModelAdmin):
    list_display = ('service', 'old_customer_price', 'new_customer_price', 'old_vendor_price',
                    'new_vendor_price', 'changed_by', 'created_at')
    search_fields = ('service__name', 'service__vendor__name')
    list_filter = ('created_at',)
    raw_id_fields = ('service', 'changed_by')
