from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from utils.helpers import generate_reference
from utils.models import BaseModel

WEEKDAY_CHOICES = [
    (0, 'Monday'), (1, 'Tuesday'), (2, 'Wednesday'), (3, 'Thursday'),
    (4, 'Friday'), (5, 'Saturday'), (6, 'Sunday'),
]


class VendorAvailability(BaseModel):
    """Weekly operating hours and slot configuration, per vendor (optionally per branch / service category)."""

    vendor = models.ForeignKey('Vendor.Vendor', on_delete=models.CASCADE, related_name='availability')
    branch = models.ForeignKey(
        'Vendor.VendorBranch', null=True, blank=True, on_delete=models.CASCADE, related_name='availability')
    service_category = models.ForeignKey(
        'Core.ServiceCategory', null=True, blank=True, on_delete=models.CASCADE, related_name='+',
        help_text="Leave empty to apply to every service of the vendor")
    weekday = models.PositiveSmallIntegerField(choices=WEEKDAY_CHOICES, db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_duration_minutes = models.PositiveSmallIntegerField(default=30, validators=[MinValueValidator(5)])
    capacity_per_slot = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    break_start = models.TimeField(null=True, blank=True)
    break_end = models.TimeField(null=True, blank=True)
    managed_by = models.CharField(
        max_length=10, choices=[('vendor', 'Vendor'), ('staff', 'Ericson staff')], default='vendor')

    class Meta:
        ordering = ['vendor', 'weekday', 'start_time']
        verbose_name_plural = 'Care center availability'
        indexes = [models.Index(fields=['vendor', 'weekday', 'active'])]

    def __str__(self):
        return f"{self.vendor.name} {self.get_weekday_display()} {self.start_time:%H:%M}-{self.end_time:%H:%M}"


class SlotBlock(BaseModel):
    """Holiday / leave / manual block. Blocks a whole day or a time window."""

    vendor = models.ForeignKey('Vendor.Vendor', on_delete=models.CASCADE, related_name='slot_blocks')
    branch = models.ForeignKey(
        'Vendor.VendorBranch', null=True, blank=True, on_delete=models.CASCADE, related_name='slot_blocks')
    date = models.DateField(db_index=True)
    start_time = models.TimeField(null=True, blank=True, help_text="Empty = whole day blocked")
    end_time = models.TimeField(null=True, blank=True)
    reason = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return f"{self.vendor.name} blocked {self.date}"


class Appointment(BaseModel):
    SOURCE_CUSTOMER = 'customer_app'
    SOURCE_STAFF = 'staff'
    SOURCE_PAYMENT_LINK = 'payment_link'
    SOURCE_CHOICES = [
        (SOURCE_CUSTOMER, 'Customer app'),
        (SOURCE_STAFF, 'Booked by staff'),
        (SOURCE_PAYMENT_LINK, 'Staff booking via payment link'),
    ]

    STATUS_PENDING_PAYMENT = 'pending_payment'
    STATUS_AWAITING_VENDOR = 'awaiting_vendor'
    STATUS_CONFIRMED = 'confirmed'
    STATUS_RESCHEDULE_PENDING = 'reschedule_pending'
    STATUS_COMPLETED = 'completed'
    STATUS_NO_SHOW = 'no_show'
    STATUS_CANCELLED = 'cancelled'
    STATUS_EXPIRED = 'expired'
    STATUS_CHOICES = [
        (STATUS_PENDING_PAYMENT, 'Pending payment'),
        (STATUS_AWAITING_VENDOR, 'Awaiting care center acceptance'),
        (STATUS_CONFIRMED, 'Confirmed'),
        (STATUS_RESCHEDULE_PENDING, 'Reschedule pending confirmation'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_NO_SHOW, 'No show'),
        (STATUS_CANCELLED, 'Cancelled'),
        (STATUS_EXPIRED, 'Expired (payment not completed)'),
    ]
    UPCOMING_STATUSES = (STATUS_AWAITING_VENDOR, STATUS_CONFIRMED, STATUS_RESCHEDULE_PENDING)

    VISIT_PENDING = 'pending'
    VISIT_VISITED = 'visited'
    VISIT_NOT_VISITED = 'not_visited'
    VISIT_CHOICES = [(VISIT_PENDING, 'Pending'), (VISIT_VISITED, 'Visited'), (VISIT_NOT_VISITED, 'Not visited')]

    PAYMENT_UNPAID = 'unpaid'
    PAYMENT_PARTIAL = 'partially_paid'
    PAYMENT_PAID = 'paid'
    PAYMENT_REFUND_PENDING = 'refund_pending'
    PAYMENT_REFUNDED = 'refunded'
    PAYMENT_PARTIAL_REFUND = 'partially_refunded'
    PAYMENT_CHOICES = [
        (PAYMENT_UNPAID, 'Unpaid'),
        (PAYMENT_PARTIAL, 'Partially paid'),
        (PAYMENT_PAID, 'Paid'),
        (PAYMENT_REFUND_PENDING, 'Refund pending'),
        (PAYMENT_PARTIAL_REFUND, 'Partially refunded'),
        (PAYMENT_REFUNDED, 'Refunded'),
    ]

    REPORT_NOT_APPLICABLE = 'not_applicable'
    REPORT_PENDING = 'pending'
    REPORT_UPLOADED = 'uploaded'
    REPORT_RELEASED = 'released'
    REPORT_CHOICES = [
        (REPORT_NOT_APPLICABLE, 'Not applicable'),
        (REPORT_PENDING, 'Report pending'),
        (REPORT_UPLOADED, 'Uploaded by care center'),
        (REPORT_RELEASED, 'Available to customer'),
    ]

    reference_number = models.CharField(max_length=30, unique=True, editable=False, blank=True)

    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='appointments')
    vendor = models.ForeignKey('Vendor.Vendor', on_delete=models.PROTECT, related_name='appointments')
    branch = models.ForeignKey(
        'Vendor.VendorBranch', null=True, blank=True, on_delete=models.SET_NULL, related_name='appointments')
    service_category = models.ForeignKey('Core.ServiceCategory', on_delete=models.PROTECT, related_name='appointments')

    booked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='bookings_made')
    booking_source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default=SOURCE_CUSTOMER, db_index=True)

    # Patient (defaults to the customer; staff may book for a dependant)
    patient_name = models.CharField(max_length=150, blank=True)
    patient_age = models.PositiveSmallIntegerField(null=True, blank=True)
    patient_gender = models.CharField(max_length=10, blank=True)
    patient_mobile = models.CharField(max_length=15, blank=True)
    customer_notes = models.TextField(blank=True)

    # Optional: the customer wants the GST invoice in a business name to claim input tax credit
    customer_gst_number = models.CharField(max_length=15, blank=True)
    customer_gst_address = models.CharField(max_length=300, blank=True)

    # Schedule
    scheduled_date = models.DateField(db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField(null=True, blank=True)
    original_date = models.DateField(null=True, blank=True)
    original_start_time = models.TimeField(null=True, blank=True)
    reschedule_count = models.PositiveSmallIntegerField(default=0)

    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default=STATUS_PENDING_PAYMENT, db_index=True)
    visit_status = models.CharField(max_length=15, choices=VISIT_CHOICES, default=VISIT_PENDING, db_index=True)
    visit_marked_at = models.DateTimeField(null=True, blank=True)
    visit_marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    vendor_remarks = models.TextField(blank=True)
    staff_remarks = models.TextField(blank=True)

    # Amounts, frozen at booking time so later price changes never alter old appointments
    base_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0, help_text="Customer price before GST")
    gst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0, help_text="Total payable by customer")
    vendor_payable_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    markup_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, help_text="Difference between customer base amount and vendor payable")
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    amount_refunded = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    payment_status = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default=PAYMENT_UNPAID, db_index=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    # Lifecycle
    vendor_accepted_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    cancellation_reason = models.CharField(max_length=255, blank=True)
    cancelled_by_role = models.CharField(max_length=20, blank=True, help_text="customer, vendor or staff")
    cancellation_charge = models.DecimalField(
        max_digits=12, decimal_places=2, default=0, help_text="Kept from the refund when the customer cancelled.")
    slot_hold_expires_at = models.DateTimeField(null=True, blank=True)

    # Report summary (files live in Medical.MedicalDocument)
    report_status = models.CharField(max_length=15, choices=REPORT_CHOICES, default=REPORT_PENDING, db_index=True)
    report_submitted_at = models.DateTimeField(null=True, blank=True)

    # Settlement link
    vendor_payout = models.ForeignKey(
        'Finance.VendorPayout', null=True, blank=True, on_delete=models.SET_NULL, related_name='appointments')

    class Meta:
        ordering = ['-scheduled_date', '-start_time']
        indexes = [
            models.Index(fields=['vendor', 'scheduled_date', 'status']),
            models.Index(fields=['customer', 'status']),
            models.Index(fields=['status', 'payment_status']),
        ]

    def __str__(self):
        return f"{self.reference_number} - {self.customer}"

    def save(self, *args, **kwargs):
        if not self.reference_number:
            self.reference_number = generate_reference('EWA', 6)
        super().save(*args, **kwargs)

    @property
    def balance_due(self):
        return max(Decimal(self.total_amount) - Decimal(self.amount_paid), Decimal('0'))

    @property
    def starts_at(self):
        from datetime import datetime
        return timezone.make_aware(datetime.combine(self.scheduled_date, self.start_time))

    @property
    def is_upcoming(self):
        return self.status in self.UPCOMING_STATUSES and self.starts_at >= timezone.now()


class AppointmentItem(models.Model):
    """One test / check-up inside an appointment. Name and prices are snapshots."""

    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name='items')
    service = models.ForeignKey('Catalog.VendorService', null=True, on_delete=models.SET_NULL, related_name='appointment_items')
    service_name = models.CharField(max_length=250)
    quantity = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)])

    vendor_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    base_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    gst_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    gst_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    markup_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f"{self.service_name} x{self.quantity}"


class AppointmentStatusHistory(models.Model):
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name='history')
    from_status = models.CharField(max_length=25, blank=True)
    to_status = models.CharField(max_length=25)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['created_at']
        verbose_name_plural = 'Appointment status history'

    def __str__(self):
        return f"{self.appointment.reference_number}: {self.from_status} -> {self.to_status}"


class RescheduleRequest(models.Model):
    """Customer / staff reschedules apply directly. Vendor reschedules wait for the customer's confirmation."""

    STATUS_PENDING = 'pending'
    STATUS_ACCEPTED = 'accepted'
    STATUS_REJECTED = 'rejected'
    STATUS_AUTO = 'auto_applied'
    STATUS_EXPIRED = 'expired'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Awaiting confirmation'),
        (STATUS_ACCEPTED, 'Accepted'),
        (STATUS_REJECTED, 'Rejected'),
        (STATUS_AUTO, 'Applied directly'),
        (STATUS_EXPIRED, 'Expired'),
    ]

    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name='reschedules')
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    requested_by_role = models.CharField(max_length=20)
    old_date = models.DateField()
    old_start_time = models.TimeField()
    new_date = models.DateField()
    new_start_time = models.TimeField()
    new_end_time = models.TimeField(null=True, blank=True)
    reason = models.CharField(max_length=255, blank=True)
    is_counter = models.BooleanField(
        default=False, help_text='The customer answered a partner proposal by suggesting another time. The original time is not available.')
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.appointment.reference_number}: {self.old_date} -> {self.new_date}"
