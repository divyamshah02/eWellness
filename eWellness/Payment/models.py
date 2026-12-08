from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from utils.helpers import generate_reference, generate_secure_token
from utils.models import BaseModel


class PaymentLink(BaseModel):
    """Secure, time limited link. Staff create it when booking on behalf of a customer (or for event fees).
    Opening it logs the customer in (session) and lands them on the payment screen."""

    PURPOSE_APPOINTMENT = 'appointment'
    PURPOSE_EVENT = 'event'
    PURPOSE_CHOICES = [(PURPOSE_APPOINTMENT, 'Appointment'), (PURPOSE_EVENT, 'Event registration')]

    STATUS_ACTIVE = 'active'
    STATUS_PAID = 'paid'
    STATUS_EXPIRED = 'expired'
    STATUS_CANCELLED = 'cancelled'
    STATUS_CHOICES = [
        (STATUS_ACTIVE, 'Active'),
        (STATUS_PAID, 'Paid'),
        (STATUS_EXPIRED, 'Expired'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    token = models.CharField(max_length=80, unique=True, editable=False, db_index=True)
    purpose = models.CharField(max_length=15, choices=PURPOSE_CHOICES, default=PURPOSE_APPOINTMENT)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='payment_links')
    appointment = models.ForeignKey(
        'Appointment.Appointment', null=True, blank=True, on_delete=models.CASCADE, related_name='payment_links')
    event_registration = models.ForeignKey(
        'Events.EventRegistration', null=True, blank=True, on_delete=models.CASCADE, related_name='payment_links')
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_ACTIVE, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    sent_via = models.JSONField(default=list, blank=True, help_text="e.g. ['sms', 'whatsapp', 'email']")
    sent_at = models.DateTimeField(null=True, blank=True)
    first_opened_at = models.DateTimeField(null=True, blank=True)
    open_count = models.PositiveIntegerField(default=0)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Link {self.token[:8]}... {self.customer} {self.amount}"

    def save(self, *args, **kwargs):
        if not self.token:
            self.token = generate_secure_token(36)
        if not self.expires_at:
            from Core.models import PlatformSetting
            hours = PlatformSetting.get_solo().payment_link_expiry_hours
            self.expires_at = timezone.now() + timedelta(hours=hours)
        super().save(*args, **kwargs)

    @property
    def is_usable(self):
        return self.active and self.status == self.STATUS_ACTIVE and self.expires_at > timezone.now()


class Payment(BaseModel):
    """One Razorpay order / transaction."""

    STATUS_CREATED = 'created'
    STATUS_PENDING = 'pending'
    STATUS_SUCCESS = 'success'
    STATUS_FAILED = 'failed'
    STATUS_REFUNDED = 'refunded'
    STATUS_PARTIAL_REFUND = 'partially_refunded'
    STATUS_CHOICES = [
        (STATUS_CREATED, 'Created'),
        (STATUS_PENDING, 'Pending'),
        (STATUS_SUCCESS, 'Success'),
        (STATUS_FAILED, 'Failed'),
        (STATUS_REFUNDED, 'Refunded'),
        (STATUS_PARTIAL_REFUND, 'Partially refunded'),
    ]
    PURPOSE_CHOICES = PaymentLink.PURPOSE_CHOICES

    payment_ref = models.CharField(max_length=30, unique=True, editable=False, blank=True)
    purpose = models.CharField(max_length=15, choices=PURPOSE_CHOICES, default='appointment', db_index=True)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='payments')
    appointment = models.ForeignKey(
        'Appointment.Appointment', null=True, blank=True, on_delete=models.PROTECT, related_name='payments')
    event_registration = models.ForeignKey(
        'Events.EventRegistration', null=True, blank=True, on_delete=models.PROTECT, related_name='payments')
    payment_link = models.ForeignKey(PaymentLink, null=True, blank=True, on_delete=models.SET_NULL, related_name='payments')

    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default='INR')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_CREATED, db_index=True)
    method = models.CharField(max_length=30, blank=True, help_text="upi / card / netbanking / wallet")

    gateway = models.CharField(max_length=20, default='razorpay')
    razorpay_order_id = models.CharField(max_length=100, blank=True, db_index=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, db_index=True)
    razorpay_signature = models.CharField(max_length=255, blank=True)
    gateway_response = models.JSONField(default=dict, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    refunded_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['status', 'created_at'])]

    def __str__(self):
        return f"{self.payment_ref} {self.amount} {self.status}"

    def save(self, *args, **kwargs):
        if not self.payment_ref:
            self.payment_ref = generate_reference('PAY', 6)
        super().save(*args, **kwargs)


class Refund(BaseModel):
    STATUS_PENDING = 'pending'
    STATUS_PROCESSED = 'processed'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [(STATUS_PENDING, 'Pending'), (STATUS_PROCESSED, 'Processed'), (STATUS_FAILED, 'Failed')]

    refund_ref = models.CharField(max_length=30, unique=True, editable=False, blank=True)
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name='refunds')
    appointment = models.ForeignKey(
        'Appointment.Appointment', null=True, blank=True, on_delete=models.SET_NULL, related_name='refunds')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    razorpay_refund_id = models.CharField(max_length=100, blank=True)
    gateway_response = models.JSONField(default=dict, blank=True)
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    processed_at = models.DateTimeField(null=True, blank=True)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    reference = models.CharField(
        max_length=100, blank=True, help_text="Bank, UPI or gateway reference entered when the refund is marked completed.")

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.refund_ref} {self.amount} {self.status}"

    def save(self, *args, **kwargs):
        if not self.refund_ref:
            self.refund_ref = generate_reference('RFD', 6)
        super().save(*args, **kwargs)


class WebhookEvent(models.Model):
    """Raw Razorpay webhooks. Stored for idempotency and debugging."""

    event_id = models.CharField(max_length=120, unique=True)
    event_type = models.CharField(max_length=80, db_index=True)
    payload = models.JSONField(default=dict)
    processed = models.BooleanField(default=False)
    error = models.TextField(blank=True)
    received_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-received_at']

    def __str__(self):
        return f"{self.event_type} {self.event_id}"
