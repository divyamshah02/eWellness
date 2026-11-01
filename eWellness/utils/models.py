from django.db import models
from django.utils import timezone


class BaseModel(models.Model):
    """Common `active` + timestamps used by every eWellness model."""
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
