from django.conf import settings
from django.db import models
from django.utils import timezone

from utils.helpers import generate_reference
from utils.models import BaseModel
from utils.storage import private_storage


class VendorPayout(BaseModel):
    """Settlement of a period to one vendor: completed (visited) appointments plus event expenses.

    Amounts are totals of the frozen appointment snapshots, so later price edits never change a past payout."""

    STATUS_DRAFT = 'draft'
    STATUS_APPROVED = 'approved'
    STATUS_PAID = 'paid'
    STATUS_ON_HOLD = 'on_hold'
    STATUS_CANCELLED = 'cancelled'
    STATUS_CHOICES = [
        (STATUS_DRAFT, 'Draft'), (STATUS_APPROVED, 'Approved for payment'), (STATUS_PAID, 'Paid'),
        (STATUS_ON_HOLD, 'On hold'), (STATUS_CANCELLED, 'Cancelled'),
    ]

    payout_ref = models.CharField(max_length=30, unique=True, editable=False, blank=True)
    vendor = models.ForeignKey('Vendor.Vendor', on_delete=models.PROTECT, related_name='payouts')
    period_from = models.DateField()
    period_to = models.DateField()

    appointments_count = models.PositiveIntegerField(default=0)
    customer_collected = models.DecimalField(max_digits=14, decimal_places=2, default=0, help_text="Total collected from customers")
    customer_base_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    customer_gst_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    vendor_payable = models.DecimalField(max_digits=14, decimal_places=2, default=0, help_text="Appointments payable to vendor")
    event_expenses = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    refund_adjustments = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tds_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    net_payable = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    margin_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0, help_text="Retained difference (internal)")

    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_DRAFT, db_index=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_mode = models.CharField(max_length=30, blank=True, help_text="NEFT / RTGS / UPI / IMPS")
    utr_number = models.CharField(max_length=60, blank=True)
    vendor_invoice_number = models.CharField(max_length=60, blank=True)
    vendor_invoice_file = models.FileField(upload_to='vendor_invoices/%Y/%m/', storage=private_storage, null=True, blank=True)
    excel_file = models.FileField(upload_to='payout_sheets/%Y/%m/', storage=private_storage, null=True, blank=True)
    notes = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-period_to', 'vendor__name']
        indexes = [models.Index(fields=['vendor', 'status'])]

    def __str__(self):
        return f"{self.payout_ref} - {self.vendor.name}"

    def save(self, *args, **kwargs):
        if not self.payout_ref:
            self.payout_ref = generate_reference('PO', 5)
        super().save(*args, **kwargs)


class FinanceExport(models.Model):
    """Log of every Excel export generated for the accounts team."""

    TYPE_CHOICES = [
        ('vendor_payables', 'Vendor payables'), ('collections', 'Customer collections'),
        ('gst', 'GST summary'), ('outstanding', 'Outstanding'), ('refunds', 'Refunds'),
        ('events', 'Events'), ('other', 'Other'),
    ]

    export_type = models.CharField(max_length=20, choices=TYPE_CHOICES, db_index=True)
    period_from = models.DateField(null=True, blank=True)
    period_to = models.DateField(null=True, blank=True)
    filters = models.JSONField(default=dict, blank=True)
    row_count = models.PositiveIntegerField(default=0)
    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.export_type} {self.created_at:%Y-%m-%d %H:%M}"
