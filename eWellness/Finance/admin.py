from django.contrib import admin

from .models import *


@admin.register(VendorPayout)
class VendorPayoutAdmin(admin.ModelAdmin):
    list_display = ('payout_ref', 'vendor', 'period_from', 'period_to', 'appointments_count',
                    'vendor_payable', 'tds_amount', 'net_payable', 'status', 'utr_number', 'paid_at')
    search_fields = ('payout_ref', 'vendor__name', 'vendor__vendor_code', 'utr_number', 'vendor_invoice_number')
    list_filter = ('status', 'payment_mode', 'period_from', 'period_to', 'paid_at')
    raw_id_fields = ('vendor', 'created_by', 'approved_by')
    readonly_fields = ('payout_ref', 'created_at', 'updated_at')
    date_hierarchy = 'period_to'


@admin.register(FinanceExport)
class FinanceExportAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'export_type', 'period_from', 'period_to', 'row_count', 'generated_by')
    list_filter = ('export_type', 'created_at')
    raw_id_fields = ('generated_by',)

    def has_add_permission(self, request):
        return False
