import os
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from utils.models import BaseModel
from utils.storage import private_storage


def medical_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"medical/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{ext}"


class MedicalDocument(BaseModel):
    """Prescription image / medical report. Stored in private storage and only streamed
    after a permission check (customer: own files, HOD / manager: authorised files,
    executive: availability status only)."""

    TYPE_PRESCRIPTION = 'prescription'
    TYPE_REPORT = 'report'
    TYPE_OTHER = 'other'
    TYPE_CHOICES = [(TYPE_PRESCRIPTION, 'Prescription'), (TYPE_REPORT, 'Medical report'), (TYPE_OTHER, 'Other')]

    STATUS_UPLOADED = 'uploaded'
    STATUS_RELEASED = 'released'
    STATUS_WITHHELD = 'withheld'
    STATUS_CHOICES = [
        (STATUS_UPLOADED, 'Uploaded (awaiting release)'),
        (STATUS_RELEASED, 'Available to customer'),
        (STATUS_WITHHELD, 'Withheld by staff'),
    ]

    appointment = models.ForeignKey('Appointment.Appointment', on_delete=models.CASCADE, related_name='documents')
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='medical_documents')
    vendor = models.ForeignKey('Vendor.Vendor', on_delete=models.PROTECT, related_name='uploaded_documents')

    document_type = models.CharField(max_length=15, choices=TYPE_CHOICES, default=TYPE_REPORT, db_index=True)
    title = models.CharField(max_length=200, blank=True)
    file = models.FileField(upload_to=medical_upload_path, storage=private_storage)
    original_filename = models.CharField(max_length=255, blank=True)
    content_type = models.CharField(max_length=100, blank=True)
    file_size = models.PositiveIntegerField(default=0)
    remarks = models.TextField(blank=True)

    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_UPLOADED, db_index=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    released_at = models.DateTimeField(null=True, blank=True)
    customer_notified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['customer', 'document_type', 'status'])]

    def __str__(self):
        return f"{self.get_document_type_display()} - {self.appointment.reference_number}"

    @property
    def visible_to_customer(self):
        return self.active and self.status == self.STATUS_RELEASED


class DocumentAccessLog(models.Model):
    ACTION_VIEW = 'view'
    ACTION_DOWNLOAD = 'download'
    ACTION_DENIED = 'denied'
    ACTION_CHOICES = [(ACTION_VIEW, 'Viewed'), (ACTION_DOWNLOAD, 'Downloaded'), (ACTION_DENIED, 'Access denied')]

    document = models.ForeignKey(MedicalDocument, on_delete=models.CASCADE, related_name='access_logs')
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    role = models.CharField(max_length=20, blank=True)
    action = models.CharField(max_length=10, choices=ACTION_CHOICES, default=ACTION_VIEW)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.action} {self.document_id} by {self.user_id}"
