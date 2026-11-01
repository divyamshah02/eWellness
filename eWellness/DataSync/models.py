from django.conf import settings
from django.db import models
from django.utils import timezone

from utils.helpers import generate_secure_token, hash_token
from utils.models import BaseModel


class APIAccessToken(BaseModel):
    """Token for machine to machine access.

    VENDOR  : used by a vendor to push / update their own tests and prices.
    PARTNER : used by a third party to push service providers (vendors) and, optionally, their tests.

    Only the SHA-256 hash is stored. The raw token is shown to the staff member once, at creation."""

    KIND_VENDOR = 'vendor'
    KIND_PARTNER = 'partner'
    KIND_CHOICES = [
        (KIND_VENDOR, 'Vendor (tests and prices)'),
        (KIND_PARTNER, 'Third party (service providers)'),
    ]

    SCOPE_PUSH_SERVICES = 'push_services'
    SCOPE_PUSH_VENDORS = 'push_vendors'
    SCOPE_READ_APPOINTMENTS = 'read_appointments'

    kind = models.CharField(max_length=10, choices=KIND_CHOICES, db_index=True)
    name = models.CharField(max_length=150, help_text="Label, e.g. 'Apollo Diagnostics production'")
    vendor = models.ForeignKey(
        'Vendor.Vendor', null=True, blank=True, on_delete=models.CASCADE, related_name='api_tokens',
        help_text="Required for vendor tokens. The token can only touch this vendor's data.")
    partner_name = models.CharField(max_length=150, blank=True, help_text="Required for third party tokens")

    token_prefix = models.CharField(max_length=12, editable=False, db_index=True)
    token_hash = models.CharField(max_length=64, unique=True, editable=False)

    scopes = models.JSONField(default=list, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    rate_limit_per_minute = models.PositiveIntegerField(default=60)
    allowed_ips = models.JSONField(default=list, blank=True, help_text="Empty = any IP")

    # per token override of platform auto approve; null = follow the platform setting
    auto_approve_override = models.BooleanField(null=True, blank=True)

    last_used_at = models.DateTimeField(null=True, blank=True)
    last_used_ip = models.GenericIPAddressField(null=True, blank=True)
    total_requests = models.PositiveBigIntegerField(default=0)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'API access token'

    def __str__(self):
        return f"{self.get_kind_display()}: {self.name}"

    @classmethod
    def issue(cls, **kwargs):
        """Create a token and return (instance, raw_token). The raw token is not recoverable later."""
        raw = "ewk_" + generate_secure_token(32)
        instance = cls(token_prefix=raw[:12], token_hash=hash_token(raw), **kwargs)
        instance.save()
        return instance, raw

    @classmethod
    def authenticate(cls, raw_token):
        if not raw_token:
            return None
        token = cls.objects.select_related('vendor').filter(
            token_hash=hash_token(raw_token), active=True, revoked_at__isnull=True).first()
        if token and token.expires_at and token.expires_at < timezone.now():
            return None
        return token

    @property
    def is_valid(self):
        if not self.active or self.revoked_at:
            return False
        return not (self.expires_at and self.expires_at < timezone.now())

    def revoke(self, user=None):
        self.active = False
        self.revoked_at = timezone.now()
        self.revoked_by = user
        self.save(update_fields=['active', 'revoked_at', 'revoked_by', 'updated_at'])


class DataSyncBatch(models.Model):
    """One push request (API) or one bulk Excel upload. Staff review and approve the contents."""

    CHANNEL_VENDOR_API = 'vendor_api'
    CHANNEL_PARTNER_API = 'partner_api'
    CHANNEL_VENDOR_PORTAL = 'vendor_portal'
    CHANNEL_STAFF_UPLOAD = 'staff_upload'
    CHANNEL_CHOICES = [
        (CHANNEL_VENDOR_API, 'Vendor API'),
        (CHANNEL_PARTNER_API, 'Third party API'),
        (CHANNEL_VENDOR_PORTAL, 'Vendor portal upload'),
        (CHANNEL_STAFF_UPLOAD, 'Staff bulk upload'),
    ]
    TYPE_SERVICES = 'services'
    TYPE_VENDORS = 'vendors'
    TYPE_CHOICES = [(TYPE_SERVICES, 'Tests and prices'), (TYPE_VENDORS, 'Vendors')]

    STATUS_PENDING = 'pending_review'
    STATUS_APPROVED = 'approved'
    STATUS_PARTIAL = 'partially_approved'
    STATUS_REJECTED = 'rejected'
    STATUS_AUTO = 'auto_approved'
    STATUS_FAILED = 'failed'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending review'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_PARTIAL, 'Partially approved'),
        (STATUS_REJECTED, 'Rejected'),
        (STATUS_AUTO, 'Auto approved'),
        (STATUS_FAILED, 'Failed'),
    ]

    batch_ref = models.CharField(max_length=30, unique=True, editable=False, blank=True)
    channel = models.CharField(max_length=20, choices=CHANNEL_CHOICES, db_index=True)
    data_type = models.CharField(max_length=10, choices=TYPE_CHOICES, db_index=True)
    token = models.ForeignKey(APIAccessToken, null=True, blank=True, on_delete=models.SET_NULL, related_name='batches')
    vendor = models.ForeignKey('Vendor.Vendor', null=True, blank=True, on_delete=models.SET_NULL, related_name='sync_batches')
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    source_file = models.FileField(upload_to='sync_batches/%Y/%m/', null=True, blank=True)

    total_records = models.PositiveIntegerField(default=0)
    created_count = models.PositiveIntegerField(default=0)
    updated_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)
    pending_count = models.PositiveIntegerField(default=0)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    auto_approved = models.BooleanField(default=False)
    errors = models.JSONField(default=list, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Data sync batches'

    def __str__(self):
        return f"{self.batch_ref} ({self.get_channel_display()})"

    def save(self, *args, **kwargs):
        if not self.batch_ref:
            from utils.helpers import generate_reference
            self.batch_ref = generate_reference('SYN', 6)
        super().save(*args, **kwargs)


class DataSyncItem(models.Model):
    """Link between a batch and every vendor / service it created or changed."""

    batch = models.ForeignKey(DataSyncBatch, on_delete=models.CASCADE, related_name='items')
    vendor = models.ForeignKey('Vendor.Vendor', null=True, blank=True, on_delete=models.CASCADE, related_name='sync_items')
    service = models.ForeignKey('Catalog.VendorService', null=True, blank=True, on_delete=models.CASCADE, related_name='sync_items')
    action = models.CharField(max_length=10, choices=[('created', 'Created'), ('updated', 'Updated')])
    payload = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f"{self.batch.batch_ref} - {self.action}"


class APIRequestLog(models.Model):
    token = models.ForeignKey(APIAccessToken, null=True, blank=True, on_delete=models.SET_NULL, related_name='request_logs')
    method = models.CharField(max_length=10)
    path = models.CharField(max_length=255)
    status_code = models.PositiveSmallIntegerField()
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    request_size = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.method} {self.path} {self.status_code}"
