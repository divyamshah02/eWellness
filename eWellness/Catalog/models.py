from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from utils.models import BaseModel


class TestCategory(BaseModel):
    """Group of tests/services, e.g. Blood tests, Radiology, Cardiac, Dental, Eye."""

    service_category = models.ForeignKey(
        'Core.ServiceCategory', null=True, blank=True, on_delete=models.SET_NULL, related_name='test_categories')
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    icon = models.CharField(max_length=60, blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['display_order', 'name']
        verbose_name_plural = 'Test categories'

    def __str__(self):
        return self.name


class MasterTest(BaseModel):
    """Optional normalised test list. Vendor offerings link to it so the same test can be
    compared across vendors. Vendors that push free-text tests simply leave it empty."""

    name = models.CharField(max_length=200, db_index=True)
    code = models.CharField(max_length=50, blank=True, db_index=True)
    category = models.ForeignKey(TestCategory, null=True, blank=True, on_delete=models.SET_NULL, related_name='master_tests')
    description = models.TextField(blank=True)
    preparation_instructions = models.TextField(blank=True, help_text="e.g. 8-12 hours fasting")
    sample_type = models.CharField(max_length=80, blank=True)
    fasting_required = models.BooleanField(default=False)

    class Meta:
        ordering = ['name']
        indexes = [models.Index(fields=['name', 'active'])]

    def __str__(self):
        return self.name


class VendorServiceQuerySet(models.QuerySet):
    def live(self):
        """What a customer can see and book: approved and active, never a doctor group itself,
        and a doctor only while the consultation they belong to is live too."""
        return self.filter(status='approved', active=True, is_group=False).filter(
            models.Q(parent__isnull=True) | models.Q(parent__status='approved', parent__active=True))

    def live_groups(self):
        return self.filter(status='approved', active=True, is_group=True)


class VendorService(BaseModel):
    """A test / check-up / package a vendor offers, with its price. This is what customers book.

    A consultation can also be a group (`is_group`), for example "Cardiologist Consultation". The group
    has no price. Each doctor in it is a child service (`parent` set) with their own MRP, rate and GST,
    approved and booked exactly like a test. Doctors are details on a service, never separate accounts.

    Live data (what customers see) is always the main fields while status is 'approved'.
    When a vendor edits an already approved service and auto approve is OFF, the new values are
    parked in `pending_changes` and only applied once staff approves, so the live price is never
    changed silently."""

    TYPE_TEST = 'test'
    TYPE_PACKAGE = 'package'
    TYPE_CONSULTATION = 'consultation'
    TYPE_CHECKUP = 'checkup'
    TYPE_CHOICES = [
        (TYPE_TEST, 'Test'),
        (TYPE_PACKAGE, 'Package'),
        (TYPE_CONSULTATION, 'Consultation'),
        (TYPE_CHECKUP, 'Check-up'),
    ]

    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending approval'),
        (STATUS_APPROVED, 'Approved (live)'),
        (STATUS_REJECTED, 'Rejected'),
    ]

    SOURCE_STAFF = 'staff'
    SOURCE_VENDOR_PORTAL = 'vendor_portal'
    SOURCE_VENDOR_API = 'vendor_api'
    SOURCE_PARTNER_API = 'partner_api'
    SOURCE_BULK = 'bulk_upload'
    SOURCE_CHOICES = [
        (SOURCE_STAFF, 'Staff'),
        (SOURCE_VENDOR_PORTAL, 'Vendor portal'),
        (SOURCE_VENDOR_API, 'Vendor API'),
        (SOURCE_PARTNER_API, 'Third party API'),
        (SOURCE_BULK, 'Bulk upload'),
    ]

    vendor = models.ForeignKey('Vendor.Vendor', on_delete=models.CASCADE, related_name='services')
    branch = models.ForeignKey(
        'Vendor.VendorBranch', null=True, blank=True, on_delete=models.SET_NULL, related_name='services',
        help_text="Leave empty if the service is available at every branch of the vendor.")
    service_category = models.ForeignKey(
        'Core.ServiceCategory', on_delete=models.PROTECT, related_name='vendor_services',
        help_text="DC Test / Dental Check-up / Eye Check-up / OPD")
    category = models.ForeignKey(TestCategory, null=True, blank=True, on_delete=models.SET_NULL, related_name='vendor_services')
    master_test = models.ForeignKey(MasterTest, null=True, blank=True, on_delete=models.SET_NULL, related_name='vendor_services')

    service_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_TEST, db_index=True)

    # --- Consultation groups and the doctors inside them ---
    is_group = models.BooleanField(
        default=False, help_text="A consultation that lists doctors. It has no price, each doctor is priced.")
    parent = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.CASCADE, related_name='doctors',
        help_text="Set on a doctor: the consultation group this doctor belongs to.")
    doctor_name = models.CharField(max_length=150, blank=True)
    doctor_qualification = models.CharField(max_length=200, blank=True)
    doctor_experience_years = models.PositiveSmallIntegerField(null=True, blank=True)
    doctor_registration_no = models.CharField(max_length=60, blank=True)
    doctor_languages = models.CharField(max_length=200, blank=True)

    name = models.CharField(max_length=250, db_index=True)
    code = models.CharField(max_length=60, blank=True, help_text="Vendor's own test code")
    external_id = models.CharField(max_length=100, blank=True, help_text="Id in the vendor's / partner's system")
    description = models.TextField(blank=True)
    includes = models.JSONField(default=list, blank=True, help_text="Parameters included in a package")
    preparation_instructions = models.TextField(blank=True)
    sample_type = models.CharField(max_length=80, blank=True)
    fasting_required = models.BooleanField(default=False)
    report_tat_hours = models.PositiveIntegerField(null=True, blank=True, help_text="Report turnaround time")
    home_collection_available = models.BooleanField(default=False)
    duration_minutes = models.PositiveSmallIntegerField(default=30, help_text="Slot length needed")

    # --- Pricing ---
    mrp = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    vendor_price = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(0)],
        help_text="Rate agreed with the vendor. This is the basis of the vendor payout.")
    MARKUP_NONE = 'none'
    MARKUP_PERCENT = 'percent'
    MARKUP_FLAT = 'flat'
    MARKUP_CHOICES = [(MARKUP_NONE, 'No markup'), (MARKUP_PERCENT, 'Percentage'), (MARKUP_FLAT, 'Flat amount')]
    markup_type = models.CharField(max_length=10, choices=MARKUP_CHOICES, default=MARKUP_NONE)
    markup_value = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    customer_price = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, blank=True, validators=[MinValueValidator(0)],
        help_text="Price shown to and paid by the customer (before GST if 'price excludes GST'). "
                  "Auto-calculated from vendor price + markup when left at 0.")
    gst_percent = models.DecimalField(
        max_digits=5, decimal_places=2, default=0, validators=[MinValueValidator(0), MaxValueValidator(100)])
    price_includes_gst = models.BooleanField(default=True)

    # --- Approval ---
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    pending_changes = models.JSONField(default=dict, blank=True)
    pending_changes_at = models.DateTimeField(null=True, blank=True)
    submitted_via = models.CharField(max_length=20, choices=SOURCE_CHOICES, default=SOURCE_STAFF)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.CharField(max_length=255, blank=True)

    is_featured = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)

    objects = VendorServiceQuerySet.as_manager()

    class Meta:
        ordering = ['display_order', 'name']
        indexes = [
            models.Index(fields=['vendor', 'status', 'active']),
            models.Index(fields=['service_category', 'status', 'active']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['vendor', 'external_id'],
                condition=~models.Q(external_id=''),
                name='uniq_vendorservice_external_id',
            ),
        ]

    def __str__(self):
        return f"{self.name} - {self.vendor.name}"

    def calculate_customer_price(self):
        vendor_price = Decimal(self.vendor_price or 0)
        if self.markup_type == self.MARKUP_PERCENT:
            return (vendor_price * (100 + Decimal(self.markup_value)) / 100).quantize(Decimal('0.01'))
        if self.markup_type == self.MARKUP_FLAT:
            return (vendor_price + Decimal(self.markup_value)).quantize(Decimal('0.01'))
        return vendor_price

    def save(self, *args, **kwargs):
        # MRP is what the customer pays (before GST). The vendor rate is only what we pay the vendor.
        mrp = Decimal(str(self.mrp or 0))
        if mrp > 0:
            self.mrp = self.customer_price = mrp
        elif not self.customer_price:
            self.customer_price = self.calculate_customer_price()
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'mrp' in update_fields:
            kwargs['update_fields'] = set(update_fields) | {'customer_price'}
        super().save(*args, **kwargs)

    @property
    def is_doctor(self):
        return self.parent_id is not None

    @property
    def display_name(self):
        """What customers, bookings and invoices show. A doctor reads "Cardiologist Consultation - Dr. Meera Shah"."""
        if self.parent_id:
            return f"{self.parent.name} - {self.doctor_name or self.name}"
        return self.name

    @property
    def is_live(self):
        return self.active and self.status == self.STATUS_APPROVED

    @property
    def has_pending_changes(self):
        return bool(self.pending_changes)

    # Both prices are entered before GST. `price_includes_gst` is kept only for old rows and is no longer used.
    #   customer pays  customer_price + GST            e.g. 500 + 90 = 590
    #   vendor gets    vendor_price + GST (if the vendor is GST registered)   e.g. 350 + 63 = 413
    @property
    def base_amount(self):
        """What the customer pays before GST (the test price)."""
        return Decimal(self.customer_price).quantize(Decimal('0.01'))

    @property
    def gst_amount(self):
        return (self.base_amount * Decimal(self.gst_percent or 0) / 100).quantize(Decimal('0.01'))

    @property
    def payable_amount(self):
        """What the customer finally pays, GST included."""
        return (self.base_amount + self.gst_amount).quantize(Decimal('0.01'))

    @property
    def vendor_gst_amount(self):
        if not self.vendor.gst_registered:
            return Decimal('0.00')
        return (Decimal(self.vendor_price) * Decimal(self.gst_percent or 0) / 100).quantize(Decimal('0.01'))

    @property
    def vendor_payable_amount(self):
        """What we pay the vendor for one booking of this test, GST included."""
        return (Decimal(self.vendor_price) + self.vendor_gst_amount).quantize(Decimal('0.01'))

    def apply_pending_changes(self, reviewer=None):
        for field, value in self.pending_changes.items():
            setattr(self, field, value)
        self.pending_changes = {}
        self.pending_changes_at = None
        self.status = self.STATUS_APPROVED
        self.reviewed_by = reviewer
        self.reviewed_at = timezone.now()
        self.save()


class VendorServicePriceHistory(models.Model):
    """Every price change is recorded for audit and payout disputes."""

    service = models.ForeignKey(VendorService, on_delete=models.CASCADE, related_name='price_history')
    old_vendor_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    new_vendor_price = models.DecimalField(max_digits=10, decimal_places=2)
    old_customer_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    new_customer_price = models.DecimalField(max_digits=10, decimal_places=2)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Service price history'

    def __str__(self):
        return f"{self.service_id}: {self.old_customer_price} -> {self.new_customer_price}"
