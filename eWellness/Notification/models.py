from django.conf import settings
from django.db import models
from django.utils import timezone

from utils.helpers import generate_reference
from utils.models import BaseModel


class Notification(models.Model):
    """In-app notification (bell icon). Every event also fans out to NotificationDelivery rows."""

    TYPE_ACCOUNT = 'account'
    TYPE_APPOINTMENT = 'appointment'
    TYPE_RESCHEDULE = 'reschedule'
    TYPE_PAYMENT = 'payment'
    TYPE_PAYMENT_LINK = 'payment_link'
    TYPE_VISIT = 'visit'
    TYPE_REPORT = 'report'
    TYPE_EVENT = 'event'
    TYPE_VENDOR = 'vendor'
    TYPE_SYSTEM = 'system'
    TYPE_CHOICES = [
        (TYPE_ACCOUNT, 'Account'), (TYPE_APPOINTMENT, 'Appointment'), (TYPE_RESCHEDULE, 'Reschedule'),
        (TYPE_PAYMENT, 'Payment'), (TYPE_PAYMENT_LINK, 'Payment link'), (TYPE_VISIT, 'Visit status'),
        (TYPE_REPORT, 'Report'), (TYPE_EVENT, 'Event'), (TYPE_VENDOR, 'Care center'), (TYPE_SYSTEM, 'System'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    notification_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_SYSTEM, db_index=True)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=255, blank=True, help_text="Frontend path to open")
    data = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'is_read', '-created_at'])]

    def __str__(self):
        return f"{self.user_id}: {self.title}"


class NotificationDelivery(models.Model):
    CHANNEL_PUSH = 'push'
    CHANNEL_SMS = 'sms'
    CHANNEL_EMAIL = 'email'
    CHANNEL_WHATSAPP = 'whatsapp'
    CHANNEL_CHOICES = [
        (CHANNEL_PUSH, 'Push'), (CHANNEL_SMS, 'SMS'), (CHANNEL_EMAIL, 'Email'), (CHANNEL_WHATSAPP, 'WhatsApp'),
    ]
    STATUS_QUEUED = 'queued'
    STATUS_SENT = 'sent'
    STATUS_FAILED = 'failed'
    STATUS_SKIPPED = 'skipped'
    STATUS_CHOICES = [
        (STATUS_QUEUED, 'Queued'), (STATUS_SENT, 'Sent'), (STATUS_FAILED, 'Failed'), (STATUS_SKIPPED, 'Skipped'),
    ]

    notification = models.ForeignKey(
        Notification, null=True, blank=True, on_delete=models.CASCADE, related_name='deliveries')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    recipient = models.CharField(max_length=255, help_text="Mobile / email / device token")
    channel = models.CharField(max_length=10, choices=CHANNEL_CHOICES, db_index=True)
    template = models.CharField(max_length=80, blank=True)
    message = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_QUEUED, db_index=True)
    provider_message_id = models.CharField(max_length=120, blank=True)
    error = models.TextField(blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Notification deliveries'

    def __str__(self):
        return f"{self.channel} to {self.recipient} ({self.status})"


class DeviceToken(BaseModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='device_tokens')
    token = models.CharField(max_length=512, unique=True)
    platform = models.CharField(max_length=10, choices=[('web', 'Web'), ('android', 'Android'), ('ios', 'iOS')], default='web')
    last_seen_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.user_id} {self.platform}"


class SupportTicket(BaseModel):
    """'Need help' requests raised from the appointment detail page (or from anywhere in the app)."""

    STATUS_OPEN = 'open'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_RESOLVED = 'resolved'
    STATUS_CLOSED = 'closed'
    STATUS_CHOICES = [
        (STATUS_OPEN, 'Open'), (STATUS_IN_PROGRESS, 'In progress'),
        (STATUS_RESOLVED, 'Resolved'), (STATUS_CLOSED, 'Closed'),
    ]
    CATEGORY_CHOICES = [
        ('appointment', 'Appointment'), ('payment', 'Payment / refund'), ('report', 'Report'),
        ('reschedule', 'Reschedule / cancellation'), ('event', 'Event'), ('account', 'Account'), ('other', 'Other'),
    ]

    ticket_ref = models.CharField(max_length=30, unique=True, editable=False, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='support_tickets')
    appointment = models.ForeignKey(
        'Appointment.Appointment', null=True, blank=True, on_delete=models.SET_NULL, related_name='support_tickets')
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='other', db_index=True)
    subject = models.CharField(max_length=200)
    message = models.TextField()
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default=STATUS_OPEN, db_index=True)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='assigned_tickets')
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.ticket_ref} {self.subject}"

    def save(self, *args, **kwargs):
        if not self.ticket_ref:
            self.ticket_ref = generate_reference('TKT', 5)
        super().save(*args, **kwargs)


class SupportMessage(models.Model):
    ticket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name='replies')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    is_staff_reply = models.BooleanField(default=False)
    message = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"{self.ticket.ticket_ref} reply"
