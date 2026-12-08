from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from utils.models import BaseModel


class ServiceCategoryQuerySet(models.QuerySet):
    def catalog(self):
        """Categories care centers can actually offer. Coming soon and events tiles are not part of the catalog."""
        return self.filter(kind=ServiceCategory.KIND_CATALOG)


class ServiceCategory(BaseModel):
    """The tiles shown on the customer homepage:
    OPD / IPD (info only) / DC Test / Dental Check-up / Eye Check-up, plus coming soon and events tiles."""

    KIND_CATALOG = 'catalog'
    KIND_COMING_SOON = 'coming_soon'
    KIND_EVENTS = 'events'
    KIND_CHOICES = [
        (KIND_CATALOG, 'Care center catalog'),
        (KIND_COMING_SOON, 'Coming soon page'),
        (KIND_EVENTS, 'Opens the events page'),
    ]

    objects = ServiceCategoryQuerySet.as_manager()

    code = models.SlugField(max_length=30, unique=True)
    kind = models.CharField(
        max_length=12, choices=KIND_CHOICES, default=KIND_CATALOG, db_index=True,
        help_text="What the tile does. Only catalog categories can be offered by care centers.")
    events_group = models.CharField(
        max_length=20, blank=True, help_text="For events tiles: 'webinar' or 'wellness' to filter the events page.")
    name = models.CharField(max_length=100)
    short_description = models.CharField(max_length=255, blank=True)
    icon = models.CharField(max_length=60, blank=True, help_text="Icon class / key used by the frontend")
    image = models.ImageField(upload_to='service_categories/', null=True, blank=True)
    is_bookable = models.BooleanField(
        default=True,
        help_text="Untick for IPD. IPD is informational only (no booking, payment or billing).",
    )
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['display_order', 'name']
        verbose_name_plural = 'Service categories'

    def __str__(self):
        return self.name


class Branch(BaseModel):
    """Ericson / LIC branch. Used to scope staff access and customers (region wise)."""

    name = models.CharField(max_length=150)
    code = models.CharField(max_length=30, unique=True)
    region = models.CharField(max_length=100, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    pincode = models.CharField(max_length=10, blank=True)
    contact_number = models.CharField(max_length=15, blank=True)
    email = models.EmailField(blank=True)
    is_head_office = models.BooleanField(default=False)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Branches'

    def __str__(self):
        return f"{self.name} ({self.code})"


class PlatformSetting(models.Model):
    """Singleton row (pk=1) holding every business rule that staff can toggle."""

    # --- Vendor data approval ---
    auto_approve_vendor_data = models.BooleanField(
        default=False,
        help_text="ON: tests / prices pushed by vendors (API, portal) go live immediately. "
                  "OFF: they wait for staff approval.",
    )
    auto_approve_partner_vendors = models.BooleanField(
        default=False,
        help_text="ON: vendors pushed by third party partners go live immediately. "
                  "OFF: they wait for staff approval.",
    )

    # --- Appointment rules ---
    require_vendor_acceptance = models.BooleanField(
        default=True,
        help_text="ON: a paid appointment stays 'awaiting care center acceptance' until the care center accepts.",
    )
    allow_multiple_services_per_appointment = models.BooleanField(default=True)
    allow_customer_reschedule = models.BooleanField(default=True)
    customer_reschedule_needs_vendor_approval = models.BooleanField(
        default=True,
        help_text="ON: when a customer picks a new time the partner must approve it. OFF: the new time applies at once.",
    )
    allow_vendor_reschedule = models.BooleanField(
        default=True, help_text="ON: care centers can reschedule appointments. OFF: only the customer or staff can.")
    vendor_reschedule_needs_customer_confirmation = models.BooleanField(default=True)
    reschedule_cutoff_enabled = models.BooleanField(
        default=True, help_text="ON: rescheduling closes before the appointment (see the hours below). "
                                "OFF: customers can reschedule at any time until the visit is marked.")
    reschedule_cutoff_hours = models.PositiveSmallIntegerField(
        default=4, help_text="Rescheduling is blocked within this many hours of the slot.")
    max_reschedules_per_appointment = models.PositiveSmallIntegerField(default=2)
    slot_hold_minutes = models.PositiveSmallIntegerField(
        default=15, help_text="How long a slot is held while the customer is paying in-app.")

    # --- Cancellation / refund rules ---
    CHARGE_PERCENT = 'percent'
    CHARGE_AMOUNT = 'amount'
    CHARGE_CHOICES = [(CHARGE_PERCENT, 'Percentage of the amount paid'), (CHARGE_AMOUNT, 'Fixed amount (Rs)')]

    allow_customer_cancellation = models.BooleanField(
        default=True, help_text="ON: customers can cancel their own appointments.")
    cancellation_cutoff_enabled = models.BooleanField(
        default=True, help_text="ON: customers cannot cancel within the hours below of the appointment. "
                                "OFF: they can cancel at any time until the visit is marked.")
    cancellation_cutoff_hours = models.PositiveSmallIntegerField(
        default=4, help_text="Cancelling is blocked within this many hours of the slot.")
    cancellation_charge_enabled = models.BooleanField(
        default=False, help_text="ON: a cancellation charge is kept from the refund. OFF: customers get a full refund.")
    cancellation_charge_type = models.CharField(max_length=8, choices=CHARGE_CHOICES, default=CHARGE_PERCENT)
    cancellation_charge_value = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)],
        help_text="Percentage (0 to 100) or rupee amount, depending on the type above.")
    no_show_refund_percent = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(100)])

    # --- Payment link ---
    payment_link_expiry_hours = models.PositiveSmallIntegerField(
        default=24, help_text="Payment links sent by staff stop working after this many hours.")

    # --- Login / registration ---
    allow_self_registration = models.BooleanField(default=True)
    require_verification_for_self_registered = models.BooleanField(
        default=False, help_text="ON: self registered customers must be verified by staff before booking.")
    otp_expiry_minutes = models.PositiveSmallIntegerField(default=5)
    otp_max_attempts = models.PositiveSmallIntegerField(default=5)
    passcode_max_attempts = models.PositiveSmallIntegerField(default=5)
    passcode_lock_minutes = models.PositiveSmallIntegerField(default=15)

    # --- Location discovery ---
    nearby_search_radius_km = models.PositiveSmallIntegerField(default=25)
    max_search_radius_km = models.PositiveSmallIntegerField(default=100)

    # --- Pricing defaults ---
    default_gst_rate = models.DecimalField(
        max_digits=5, decimal_places=2, default=18,
        validators=[MinValueValidator(0), MaxValueValidator(100)])

    # --- Reports ---
    auto_release_reports = models.BooleanField(
        default=True,
        help_text="ON: a report submitted by a vendor is visible to the customer immediately.")

    # --- Support ---
    support_phone = models.CharField(max_length=20, blank=True)
    support_whatsapp = models.CharField(max_length=20, blank=True)
    support_email = models.EmailField(blank=True)

    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

    class Meta:
        verbose_name = 'Platform setting'
        verbose_name_plural = 'Platform settings'

    def __str__(self):
        return "Platform settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        pass

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class ActivityLog(models.Model):
    """Audit trail of important actions (login, approval, price change, report access ...)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='activity_logs')
    role = models.CharField(max_length=20, blank=True)
    action = models.CharField(max_length=100, db_index=True)
    entity_type = models.CharField(max_length=60, blank=True)
    entity_id = models.CharField(max_length=60, blank=True)
    description = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['entity_type', 'entity_id'])]

    def __str__(self):
        return f"{self.action} by {self.user_id} at {self.created_at:%Y-%m-%d %H:%M}"
