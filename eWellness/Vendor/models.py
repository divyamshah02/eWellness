from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from utils.helpers import generate_reference
from utils.models import BaseModel
from utils.storage import private_storage
from utils.validators import (
    gstin_validator, ifsc_validator, mobile_validator, pan_validator, pincode_validator,
)

LATITUDE_VALIDATORS = [MinValueValidator(-90), MaxValueValidator(90)]
LONGITUDE_VALIDATORS = [MinValueValidator(-180), MaxValueValidator(180)]


class Vendor(BaseModel):
    """Hospital / clinic / diagnostic centre / dental clinic / eye-care centre."""

    CATEGORY_HOSPITAL = 'hospital'
    CATEGORY_CLINIC = 'clinic'
    CATEGORY_DIAGNOSTIC = 'diagnostic_centre'
    CATEGORY_DENTAL = 'dental_clinic'
    CATEGORY_EYE = 'eye_care_centre'
    CATEGORY_OTHER = 'other'
    CATEGORY_CHOICES = [
        (CATEGORY_HOSPITAL, 'Hospital'),
        (CATEGORY_CLINIC, 'Clinic'),
        (CATEGORY_DIAGNOSTIC, 'Diagnostic centre'),
        (CATEGORY_DENTAL, 'Dental clinic'),
        (CATEGORY_EYE, 'Eye-care centre'),
        (CATEGORY_OTHER, 'Other'),
    ]

    SOURCE_STAFF = 'staff_manual'
    SOURCE_BULK = 'bulk_upload'
    SOURCE_PARTNER_API = 'partner_api'
    SOURCE_VENDOR_PORTAL = 'vendor_portal'
    SOURCE_CHOICES = [
        (SOURCE_STAFF, 'Manual entry by staff'),
        (SOURCE_BULK, 'Bulk Excel upload'),
        (SOURCE_PARTNER_API, 'Third party API'),
        (SOURCE_VENDOR_PORTAL, 'Vendor portal'),
    ]

    vendor_code = models.CharField(max_length=30, unique=True, editable=False, blank=True)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='vendor',
        limit_choices_to={'role': 'vendor'}, help_text="Primary login of the vendor (role = vendor)")

    # --- Basic details ---
    name = models.CharField(max_length=200, db_index=True)
    legal_name = models.CharField(max_length=200, blank=True)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default=CATEGORY_CLINIC, db_index=True)
    service_categories = models.ManyToManyField('Core.ServiceCategory', blank=True, related_name='vendors')
    description = models.TextField(blank=True)
    logo = models.ImageField(upload_to='vendors/logos/', null=True, blank=True)
    cover_image = models.ImageField(upload_to='vendors/covers/', null=True, blank=True)
    website = models.URLField(blank=True)

    # --- Meta / statutory info ---
    gst_registered = models.BooleanField(default=True)
    gst_number = models.CharField(max_length=15, blank=True, validators=[gstin_validator])
    pan_number = models.CharField(max_length=10, blank=True, validators=[pan_validator])
    registration_number = models.CharField(max_length=100, blank=True, help_text="Clinical establishment / licence no.")
    meta_info = models.JSONField(default=dict, blank=True, help_text="Any additional vendor details (GST and other)")

    # --- Contact ---
    email = models.EmailField(blank=True)
    contact_number = models.CharField(max_length=15, blank=True, validators=[mobile_validator])
    alternate_contact_number = models.CharField(max_length=15, blank=True)

    contact_person_name = models.CharField(max_length=150, blank=True)
    contact_person_designation = models.CharField(max_length=100, blank=True)
    contact_person_phone = models.CharField(max_length=15, blank=True)
    contact_person_email = models.EmailField(blank=True)

    # --- Address and coordinates (used for nearby search) ---
    address_line1 = models.CharField(max_length=255, blank=True)
    address_line2 = models.CharField(max_length=255, blank=True)
    landmark = models.CharField(max_length=150, blank=True)
    city = models.CharField(max_length=100, blank=True, db_index=True)
    state = models.CharField(max_length=100, blank=True, db_index=True)
    pincode = models.CharField(max_length=6, blank=True, validators=[pincode_validator])
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, validators=LATITUDE_VALIDATORS)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, validators=LONGITUDE_VALIDATORS)
    google_place_id = models.CharField(max_length=255, blank=True)

    # --- IPD / hospital information (informational only, no booking) ---
    is_ipd_hospital = models.BooleanField(default=False, help_text="Show in the IPD (hospitalisation) information list")
    specialities = models.JSONField(default=list, blank=True)
    facilities = models.JSONField(default=list, blank=True)
    departments = models.JSONField(default=list, blank=True)
    bed_count = models.PositiveIntegerField(null=True, blank=True)
    emergency_available = models.BooleanField(default=False)
    ambulance_available = models.BooleanField(default=False)
    cashless_available = models.BooleanField(default=False)
    accreditations = models.CharField(max_length=255, blank=True, help_text="e.g. NABH, NABL")
    ipd_helpline = models.CharField(max_length=20, blank=True)

    # --- Payout (bank) details ---
    bank_account_name = models.CharField(max_length=150, blank=True)
    bank_name = models.CharField(max_length=150, blank=True)
    bank_account_number = models.CharField(max_length=30, blank=True)
    bank_ifsc = models.CharField(max_length=11, blank=True, validators=[ifsc_validator])
    upi_id = models.CharField(max_length=100, blank=True)
    tds_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=0, validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="TDS deducted from payouts, if applicable")

    # --- Onboarding / source tracking ---
    APPROVAL_PENDING = 'pending'
    APPROVAL_APPROVED = 'approved'
    APPROVAL_REJECTED = 'rejected'
    APPROVAL_CHOICES = [
        (APPROVAL_PENDING, 'Pending approval'),
        (APPROVAL_APPROVED, 'Approved (live)'),
        (APPROVAL_REJECTED, 'Rejected'),
    ]
    approval_status = models.CharField(
        max_length=10, choices=APPROVAL_CHOICES, default=APPROVAL_APPROVED, db_index=True,
        help_text="Vendors pushed by partner APIs stay pending until staff approves (unless auto-approve is ON).")
    rejection_reason = models.CharField(max_length=255, blank=True)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default=SOURCE_STAFF, db_index=True)
    partner_name = models.CharField(max_length=150, blank=True, help_text="Third party that pushed this vendor")
    external_id = models.CharField(max_length=100, blank=True, help_text="Id of the vendor in the partner's system")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    approved_at = models.DateTimeField(null=True, blank=True)
    internal_notes = models.TextField(blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['name']
        indexes = [
            models.Index(fields=['latitude', 'longitude']),
            models.Index(fields=['category', 'active']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['partner_name', 'external_id'],
                condition=~models.Q(external_id=''),
                name='uniq_vendor_partner_external_id',
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.vendor_code})"

    def save(self, *args, **kwargs):
        if not self.vendor_code:
            self.vendor_code = generate_reference('EWV', 5)
        super().save(*args, **kwargs)

    @property
    def full_address(self):
        parts = [self.address_line1, self.address_line2, self.landmark, self.city, self.state, self.pincode]
        return ", ".join(p for p in parts if p)

    @property
    def has_coordinates(self):
        return self.latitude is not None and self.longitude is not None


class VendorBranch(BaseModel):
    """Physical branch of a vendor. Services / prices can be defined per branch."""

    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='branches')
    name = models.CharField(max_length=200)
    branch_code = models.CharField(max_length=50, blank=True)
    is_main = models.BooleanField(default=False)

    contact_number = models.CharField(max_length=15, blank=True, validators=[mobile_validator])
    email = models.EmailField(blank=True)
    contact_person_name = models.CharField(max_length=150, blank=True)
    contact_person_phone = models.CharField(max_length=15, blank=True)

    address_line1 = models.CharField(max_length=255, blank=True)
    address_line2 = models.CharField(max_length=255, blank=True)
    landmark = models.CharField(max_length=150, blank=True)
    city = models.CharField(max_length=100, blank=True, db_index=True)
    state = models.CharField(max_length=100, blank=True)
    pincode = models.CharField(max_length=6, blank=True, validators=[pincode_validator])
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, validators=LATITUDE_VALIDATORS)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, validators=LONGITUDE_VALIDATORS)
    google_place_id = models.CharField(max_length=255, blank=True)

    external_id = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ['vendor__name', '-is_main', 'name']
        verbose_name_plural = 'Vendor branches'
        indexes = [models.Index(fields=['latitude', 'longitude'])]
        constraints = [
            models.UniqueConstraint(
                fields=['vendor', 'external_id'],
                condition=~models.Q(external_id=''),
                name='uniq_vendorbranch_external_id',
            ),
        ]

    def __str__(self):
        return f"{self.vendor.name} - {self.name}"

    @property
    def full_address(self):
        parts = [self.address_line1, self.address_line2, self.landmark, self.city, self.state, self.pincode]
        return ", ".join(p for p in parts if p)


class VendorMember(BaseModel):
    """Additional logins of a vendor (front desk, branch manager ...)."""

    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='members')
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='vendor_membership',
        limit_choices_to={'role': 'vendor'})
    branch = models.ForeignKey(
        VendorBranch, null=True, blank=True, on_delete=models.SET_NULL, related_name='members',
        help_text="Restrict this login to one branch")
    designation = models.CharField(max_length=100, blank=True)
    can_manage_services = models.BooleanField(default=False)
    can_manage_appointments = models.BooleanField(default=True)
    can_upload_reports = models.BooleanField(default=True)
    can_view_finance = models.BooleanField(default=False)

    class Meta:
        ordering = ['vendor__name']

    def __str__(self):
        return f"{self.user} @ {self.vendor.name}"


class VendorDocument(BaseModel):
    TYPE_GST = 'gst_certificate'
    TYPE_PAN = 'pan_card'
    TYPE_LICENCE = 'licence'
    TYPE_AGREEMENT = 'agreement'
    TYPE_CANCELLED_CHEQUE = 'cancelled_cheque'
    TYPE_OTHER = 'other'
    TYPE_CHOICES = [
        (TYPE_GST, 'GST certificate'),
        (TYPE_PAN, 'PAN card'),
        (TYPE_LICENCE, 'Clinical establishment / licence'),
        (TYPE_AGREEMENT, 'Agreement'),
        (TYPE_CANCELLED_CHEQUE, 'Cancelled cheque'),
        (TYPE_OTHER, 'Other'),
    ]

    vendor = models.ForeignKey(Vendor, on_delete=models.CASCADE, related_name='documents')
    document_type = models.CharField(max_length=30, choices=TYPE_CHOICES, default=TYPE_OTHER)
    title = models.CharField(max_length=150, blank=True)
    file = models.FileField(upload_to='vendor_documents/%Y/%m/', storage=private_storage)
    valid_till = models.DateField(null=True, blank=True)
    is_verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    verified_at = models.DateTimeField(null=True, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.vendor.name} - {self.get_document_type_display()}"
