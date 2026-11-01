from django.contrib import admin
from .models import *


class VendorBranchInline(admin.TabularInline):
    model = VendorBranch
    extra = 0
    fields = ('name', 'branch_code', 'is_main', 'city', 'latitude', 'longitude', 'contact_number', 'active')
    show_change_link = True


class VendorMemberInline(admin.TabularInline):
    model = VendorMember
    extra = 0
    raw_id_fields = ('user',)
    autocomplete_fields = ('branch',)


class VendorDocumentInline(admin.TabularInline):
    model = VendorDocument
    extra = 0
    fields = ('document_type', 'title', 'file', 'valid_till', 'is_verified')


@admin.register(Vendor)
class VendorAdmin(admin.ModelAdmin):
    list_display = ('vendor_code', 'name', 'category', 'city', 'state', 'contact_number', 'gst_number',
                    'source', 'approval_status', 'is_ipd_hospital', 'active', 'created_at')
    search_fields = ('vendor_code', 'name', 'legal_name', 'contact_number', 'email', 'gst_number',
                     'city', 'pincode', 'contact_person_name', 'external_id')
    list_filter = ('approval_status', 'category', 'source', 'state', 'city', 'is_ipd_hospital', 'gst_registered',
                   'service_categories', 'active', 'created_at')
    raw_id_fields = ('user', 'approved_by')
    filter_horizontal = ('service_categories',)
    readonly_fields = ('vendor_code', 'created_at', 'updated_at')
    date_hierarchy = 'created_at'
    inlines = (VendorBranchInline, VendorMemberInline, VendorDocumentInline)
    fieldsets = (
        ('Basic', {'fields': ('vendor_code', 'name', 'legal_name', 'category', 'service_categories',
                              'description', 'logo', 'cover_image', 'website', 'user', 'active', 'display_order')}),
        ('Statutory / meta info', {'fields': ('gst_registered', 'gst_number', 'pan_number',
                                              'registration_number', 'meta_info')}),
        ('Contact', {'fields': ('email', 'contact_number', 'alternate_contact_number')}),
        ('Contact person', {'fields': ('contact_person_name', 'contact_person_designation',
                                       'contact_person_phone', 'contact_person_email')}),
        ('Address and location', {'fields': ('address_line1', 'address_line2', 'landmark', 'city', 'state',
                                             'pincode', 'latitude', 'longitude', 'google_place_id')}),
        ('IPD / hospital information', {'classes': ('collapse',), 'fields': (
            'is_ipd_hospital', 'specialities', 'facilities', 'departments', 'bed_count', 'emergency_available',
            'ambulance_available', 'cashless_available', 'accreditations', 'ipd_helpline')}),
        ('Payout details', {'fields': ('bank_account_name', 'bank_name', 'bank_account_number', 'bank_ifsc',
                                       'upi_id', 'tds_percent')}),
        ('Onboarding', {'fields': ('source', 'partner_name', 'external_id', 'approval_status', 'rejection_reason',
                                   'approved_by', 'approved_at', 'internal_notes', 'created_at', 'updated_at')}),
    )


@admin.register(VendorBranch)
class VendorBranchAdmin(admin.ModelAdmin):
    list_display = ('name', 'vendor', 'branch_code', 'is_main', 'city', 'state', 'contact_number', 'active')
    search_fields = ('name', 'vendor__name', 'branch_code', 'city', 'pincode', 'external_id')
    list_filter = ('is_main', 'state', 'city', 'active')
    raw_id_fields = ('vendor',)


@admin.register(VendorMember)
class VendorMemberAdmin(admin.ModelAdmin):
    list_display = ('user', 'vendor', 'branch', 'designation', 'can_manage_services',
                    'can_manage_appointments', 'can_upload_reports', 'can_view_finance', 'active')
    search_fields = ('user__contact_number', 'user__first_name', 'vendor__name')
    list_filter = ('can_manage_services', 'can_manage_appointments', 'can_view_finance', 'active')
    raw_id_fields = ('vendor', 'user', 'branch')


@admin.register(VendorDocument)
class VendorDocumentAdmin(admin.ModelAdmin):
    list_display = ('vendor', 'document_type', 'title', 'valid_till', 'is_verified', 'created_at')
    search_fields = ('vendor__name', 'title')
    list_filter = ('document_type', 'is_verified', 'created_at')
    raw_id_fields = ('vendor', 'verified_by', 'uploaded_by')
