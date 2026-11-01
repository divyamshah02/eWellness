from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from utils.helpers import generate_reference
from utils.models import BaseModel
from utils.storage import private_storage


class Event(BaseModel):
    TYPE_WEBINAR = 'webinar'
    TYPE_YOGA = 'yoga'
    TYPE_CAMP = 'health_camp'
    TYPE_WORKSHOP = 'workshop'
    TYPE_OTHER = 'other'
    TYPE_CHOICES = [
        (TYPE_WEBINAR, 'Webinar'), (TYPE_YOGA, 'Yoga session'), (TYPE_CAMP, 'Health camp'),
        (TYPE_WORKSHOP, 'Workshop'), (TYPE_OTHER, 'Other wellness activity'),
    ]
    MODE_ONLINE = 'online'
    MODE_OFFLINE = 'offline'
    MODE_HYBRID = 'hybrid'
    MODE_CHOICES = [(MODE_ONLINE, 'Online'), (MODE_OFFLINE, 'In person'), (MODE_HYBRID, 'Hybrid')]

    STATUS_DRAFT = 'draft'
    STATUS_PUBLISHED = 'published'
    STATUS_CANCELLED = 'cancelled'
    STATUS_COMPLETED = 'completed'
    STATUS_CHOICES = [
        (STATUS_DRAFT, 'Draft'), (STATUS_PUBLISHED, 'Published'),
        (STATUS_CANCELLED, 'Cancelled'), (STATUS_COMPLETED, 'Completed'),
    ]

    event_code = models.CharField(max_length=30, unique=True, editable=False, blank=True)
    title = models.CharField(max_length=250, db_index=True)
    event_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_WEBINAR, db_index=True)
    mode = models.CharField(max_length=10, choices=MODE_CHOICES, default=MODE_ONLINE)
    short_description = models.CharField(max_length=300, blank=True)
    description = models.TextField(blank=True)
    banner = models.ImageField(upload_to='events/banners/', null=True, blank=True)
    speaker_name = models.CharField(max_length=150, blank=True)
    speaker_bio = models.TextField(blank=True)

    start_datetime = models.DateTimeField(db_index=True)
    end_datetime = models.DateTimeField()
    registration_deadline = models.DateTimeField(null=True, blank=True)

    venue_name = models.CharField(max_length=200, blank=True)
    venue_address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True, db_index=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    meeting_link = models.URLField(blank=True, help_text="Shared with registered customers only")

    vendor = models.ForeignKey(
        'Vendor.Vendor', null=True, blank=True, on_delete=models.SET_NULL, related_name='events',
        help_text="Vendor / service provider who conducts the event")
    branches = models.ManyToManyField('Core.Branch', blank=True, related_name='events',
                                      help_text="Empty = open to every branch / region")

    capacity = models.PositiveIntegerField(null=True, blank=True, help_text="Empty = unlimited participants")
    allow_waitlist = models.BooleanField(default=False)
    track_attendance = models.BooleanField(default=True)

    # Money
    is_paid = models.BooleanField(default=False, help_text="Paid for by the customer through the gateway")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    gst_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    price_includes_gst = models.BooleanField(default=True)
    vendor_cost_per_participant = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    vendor_fixed_cost = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        help_text="For free events: total amount Ericson pays the vendor")

    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_DRAFT, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        ordering = ['-start_datetime']

    def __str__(self):
        return f"{self.title} ({self.start_datetime:%d %b %Y})"

    def save(self, *args, **kwargs):
        if not self.event_code:
            self.event_code = generate_reference('EWE', 5)
        super().save(*args, **kwargs)

    @property
    def registered_count(self):
        return self.registrations.filter(status__in=EventRegistration.COUNTED_STATUSES).count()

    @property
    def seats_left(self):
        if self.capacity is None:
            return None
        return max(self.capacity - self.registered_count, 0)

    @property
    def is_open_for_registration(self):
        if self.status != self.STATUS_PUBLISHED or not self.active:
            return False
        now = timezone.now()
        if self.registration_deadline and now > self.registration_deadline:
            return False
        return now < self.end_datetime and (self.seats_left is None or self.seats_left > 0)

    @property
    def payable_amount(self):
        if not self.is_paid:
            return Decimal('0.00')
        if self.price_includes_gst:
            return Decimal(self.price)
        return (Decimal(self.price) * (100 + self.gst_percent) / 100).quantize(Decimal('0.01'))


class EventRegistration(BaseModel):
    STATUS_PENDING_PAYMENT = 'pending_payment'
    STATUS_REGISTERED = 'registered'
    STATUS_WAITLISTED = 'waitlisted'
    STATUS_ATTENDED = 'attended'
    STATUS_NO_SHOW = 'no_show'
    STATUS_CANCELLED = 'cancelled'
    STATUS_CHOICES = [
        (STATUS_PENDING_PAYMENT, 'Pending payment'), (STATUS_REGISTERED, 'Registered'),
        (STATUS_WAITLISTED, 'Waitlisted'), (STATUS_ATTENDED, 'Attended'),
        (STATUS_NO_SHOW, 'No show'), (STATUS_CANCELLED, 'Cancelled'),
    ]
    COUNTED_STATUSES = (STATUS_PENDING_PAYMENT, STATUS_REGISTERED, STATUS_ATTENDED, STATUS_NO_SHOW)

    PAYMENT_NA = 'not_required'
    PAYMENT_UNPAID = 'unpaid'
    PAYMENT_PAID = 'paid'
    PAYMENT_REFUNDED = 'refunded'
    PAYMENT_CHOICES = [
        (PAYMENT_NA, 'Free event'), (PAYMENT_UNPAID, 'Unpaid'),
        (PAYMENT_PAID, 'Paid'), (PAYMENT_REFUNDED, 'Refunded'),
    ]

    registration_ref = models.CharField(max_length=30, unique=True, editable=False, blank=True)
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='registrations')
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='event_registrations')
    registered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    participants = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_REGISTERED, db_index=True)
    payment_status = models.CharField(max_length=15, choices=PAYMENT_CHOICES, default=PAYMENT_NA, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    attended_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=255, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['event', 'customer'],
                condition=~models.Q(status='cancelled'),
                name='uniq_active_registration_per_customer_event',
            ),
        ]

    def __str__(self):
        return f"{self.registration_ref} - {self.customer}"

    def save(self, *args, **kwargs):
        if not self.registration_ref:
            self.registration_ref = generate_reference('REG', 6)
        super().save(*args, **kwargs)


class EventExpense(BaseModel):
    """Vendor expense / invoice style internal record for the accounts team (free events and event costs)."""

    STATUS_UNPAID = 'unpaid'
    STATUS_PAID = 'paid'
    STATUS_CHOICES = [(STATUS_UNPAID, 'Payable'), (STATUS_PAID, 'Paid')]

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='expenses')
    vendor = models.ForeignKey('Vendor.Vendor', on_delete=models.PROTECT, related_name='event_expenses')
    description = models.CharField(max_length=255, blank=True)
    base_amount = models.DecimalField(max_digits=12, decimal_places=2)
    gst_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    gst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    vendor_invoice_number = models.CharField(max_length=60, blank=True)
    vendor_invoice_date = models.DateField(null=True, blank=True)
    vendor_invoice_file = models.FileField(upload_to='event_invoices/%Y/%m/', storage=private_storage, null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_UNPAID, db_index=True)
    vendor_payout = models.ForeignKey(
        'Finance.VendorPayout', null=True, blank=True, on_delete=models.SET_NULL, related_name='event_expense_items')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.event.title} - {self.vendor.name} {self.total_amount}"
