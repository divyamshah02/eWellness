from django.conf import settings
from django.core.files.storage import FileSystemStorage


def private_storage():
    """Storage outside MEDIA_ROOT. Files here are never publicly served."""
    return FileSystemStorage(location=str(settings.PRIVATE_MEDIA_ROOT), base_url=None)
