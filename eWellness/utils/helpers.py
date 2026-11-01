import hashlib
import secrets
from decimal import Decimal, ROUND_HALF_UP

from django.utils import timezone

_REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_reference(prefix, length=6):
    """Human friendly unique reference, e.g. EWA-260111-K7M2QP"""
    code = ''.join(secrets.choice(_REF_ALPHABET) for _ in range(length))
    return f"{prefix}-{timezone.localdate():%y%m%d}-{code}"


def generate_secure_token(nbytes=36):
    """URL safe random token used for payment links and API keys."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token):
    return hashlib.sha256(raw_token.encode()).hexdigest()


def normalize_mobile(value):
    """Return the 10 digit Indian mobile (or the bare digits for other lengths).

    Accepts '+91 98765 43210', '098765-43210', '919876543210' and so on.
    Returns '' when nothing usable is left.
    """
    digits = ''.join(ch for ch in str(value or '') if ch.isdigit())
    if len(digits) == 12 and digits.startswith('91'):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith('0'):
        digits = digits[1:]
    return digits


def mask_mobile(mobile):
    return f"{mobile[:2]}{'*' * max(len(mobile) - 5, 0)}{mobile[-3:]}" if len(mobile) >= 6 else mobile


def get_client_ip(request):
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def money(value):
    """Round to 2 decimals using commercial rounding."""
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
