import secrets
import time
from datetime import timedelta
from functools import lru_cache

from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from Core.models import ActivityLog, PlatformSetting
from .models import CustomerProfile, LoginHistory, OTPVerification, User

from utils.exceptions import ServiceError
from utils.helpers import get_client_ip, mask_mobile
from utils.roles import home_url_for
from urllib.parse import urlencode

OTP_LENGTH = 6
RESEND_COOLDOWN_SECONDS = 30
MAX_OTP_PER_MOBILE_PER_HOUR = 6
MAX_OTP_PER_IP_PER_HOUR = 30


def _user_agent(request):
    return request.META.get('HTTP_USER_AGENT', '')[:300]


def _log_login(request, mobile, user=None, success=True, reason='', method=LoginHistory.METHOD_OTP):
    LoginHistory.objects.create(
        user=user, mobile=mobile, method=method, success=success, failure_reason=reason[:200],
        ip_address=get_client_ip(request), user_agent=_user_agent(request))


def send_login_otp(request, mobile):
    """Create and 'send' a login OTP. Returns the payload for the API response."""
    config = PlatformSetting.get_solo()
    now = timezone.now()
    ip = get_client_ip(request)

    existing_user = User.objects.filter(contact_number=mobile).first()
    if existing_user and not existing_user.is_active:
        raise ServiceError("This account is disabled. Please contact support.", 403)
    if not existing_user and not config.allow_self_registration:
        raise ServiceError("This mobile number is not registered. Please contact support.", 403)

    recent = OTPVerification.objects.filter(
        mobile=mobile, purpose=OTPVerification.PURPOSE_LOGIN, created_at__gte=now - timedelta(hours=1))
    last = recent.first()
    if last:
        wait = RESEND_COOLDOWN_SECONDS - int((now - last.created_at).total_seconds())
        if wait > 0:
            raise ServiceError(f"Please wait {wait}s before requesting another OTP.", 429, retry_after=wait)
    if recent.count() >= MAX_OTP_PER_MOBILE_PER_HOUR:
        raise ServiceError("Too many OTP requests for this number. Try again in an hour.", 429)
    if ip and OTPVerification.objects.filter(ip_address=ip, created_at__gte=now - timedelta(hours=1)).count() \
            >= MAX_OTP_PER_IP_PER_HOUR:
        raise ServiceError("Too many OTP requests from this device. Try again later.", 429)

    code = ''.join(secrets.choice('0123456789') for _ in range(OTP_LENGTH))
    expiry = timedelta(minutes=config.otp_expiry_minutes)
    OTPVerification.objects.create(
        mobile=mobile, otp=code, purpose=OTPVerification.PURPOSE_LOGIN,
        ip_address=ip, expires_at=now + expiry)

    # SMS provider hook goes here. Until it is connected the OTP is returned in the response.
    payload = {
        'mobile': mobile,
        'masked_mobile': mask_mobile(mobile),
        'is_new_user': existing_user is None,
        'expires_in': int(expiry.total_seconds()),
        'resend_in': RESEND_COOLDOWN_SECONDS,
        'otp_length': OTP_LENGTH,
    }
    if settings.OTP_RETURN_IN_RESPONSE:
        payload['otp'] = code
    return payload


def _split_name(full_name):
    parts = full_name.strip().split()
    return (parts[0], ' '.join(parts[1:])) if parts else ('', '')


@transaction.atomic
def verify_login_otp(request, mobile, code, full_name='', reset_passcode=False, email=''):
    """Validate the OTP, create the customer if the number is new and start the session.
    A new account must give an email address: every booking and report notification is sent there."""
    config = PlatformSetting.get_solo()
    otp = OTPVerification.objects.select_for_update().filter(
        mobile=mobile, purpose=OTPVerification.PURPOSE_LOGIN, is_verified=False).first()

    if not otp or otp.is_expired:
        _log_login(request, mobile, success=False, reason='OTP expired or not requested')
        raise ServiceError("This OTP has expired. Please request a new one.", 400, otp_expired=True)
    if otp.attempt_count >= config.otp_max_attempts:
        raise ServiceError("Too many wrong attempts. Please request a new OTP.", 429, otp_expired=True)

    if not secrets.compare_digest(otp.otp, code):
        otp.attempt_count += 1
        otp.save(update_fields=['attempt_count'])
        _log_login(request, mobile, success=False, reason='Wrong OTP')
        left = max(config.otp_max_attempts - otp.attempt_count, 0)
        raise ServiceError(
            f"Incorrect OTP. {left} attempt{'s' if left != 1 else ''} left.", 400, attempts_left=left)

    user = User.objects.filter(contact_number=mobile).first()
    created = False
    if user is None:
        if not config.allow_self_registration:
            raise ServiceError("This mobile number is not registered. Please contact support.", 403)
        first_name, last_name = _split_name(full_name)
        if not first_name:
            raise ServiceError("Please enter your name to create your account.", 400, name_required=True)
        email = (email or '').strip().lower()
        if not email:
            raise ServiceError("Please enter your email address to create your account.", 400, email_required=True)
        user = User.objects.create_user(
            contact_number=mobile, first_name=first_name, last_name=last_name, role=User.ROLE_CUSTOMER, email=email)
        CustomerProfile.objects.create(
            user=user, registration_source=CustomerProfile.SOURCE_SELF, profile_completed=False)
        created = True
    elif not user.is_active:
        raise ServiceError("This account is disabled. Please contact support.", 403)

    otp.is_verified = True
    otp.save(update_fields=['is_verified'])

    user.is_mobile_verified = True
    user.last_login_ip = get_client_ip(request)
    user.save(update_fields=['is_mobile_verified', 'last_login_ip', 'updated_at'])

    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    _log_login(request, mobile, user=user)
    if user.role == User.ROLE_CUSTOMER:
        if reset_passcode and user.has_passcode:
            # The OTP just proved ownership of the number, so a forgotten passcode may be replaced.
            user.passcode_hash = ''
            user.passcode_failed_attempts = 0
            user.passcode_locked_until = None
            user.save(update_fields=['passcode_hash', 'passcode_failed_attempts', 'passcode_locked_until', 'updated_at'])
        if user.has_passcode:
            mark_passcode_verified(request, user)
    ActivityLog.objects.create(
        user=user, role=user.role, action='user_registered' if created else 'user_login',
        entity_type='User', entity_id=str(user.pk),         description=f"{user.role} logged in with mobile OTP",
        ip_address=get_client_ip(request), user_agent=_user_agent(request))
    if created:
        from Notification import services as notification_services
        notification_services.welcome(user)


    return user, created


# ---------------------------------------------------------------------------
# Admin (staff) password login
# ---------------------------------------------------------------------------
PASSWORD_MAX_FAILURES = 5
PASSWORD_MAX_FAILURES_PER_IP = 20
PASSWORD_LOCK_MINUTES = 15
PASSWORD_MIN_LENGTH = 8
WRONG_PASSWORD_REASONS = ('Wrong password', 'Unknown account')
GENERIC_PASSWORD_ERROR = "Incorrect mobile number or password."


@lru_cache(maxsize=1)
def _dummy_hash():
    return make_password('not-a-real-password')


def validate_new_password(password, user=None):
    """The rule for every password a staff member can be given."""
    password = password or ''
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ServiceError(f"The password must be at least {PASSWORD_MIN_LENGTH} characters.", 400)
    if len(password) > 128:
        raise ServiceError("The password must be 128 characters or fewer.", 400)
    if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
        raise ServiceError("The password must contain at least one letter and one number.", 400)
    if user is not None and user.contact_number and user.contact_number in password:
        raise ServiceError("The password cannot contain the mobile number.", 400)


def _password_failures(mobile, ip):
    """Wrong attempts since the last successful password login, within the lock window."""
    since = timezone.now() - timedelta(minutes=PASSWORD_LOCK_MINUTES)
    last_ok = LoginHistory.objects.filter(
        mobile=mobile, method=LoginHistory.METHOD_PASSWORD, success=True).order_by('-created_at').first()
    if last_ok and last_ok.created_at > since:
        since = last_ok.created_at
    base = LoginHistory.objects.filter(
        method=LoginHistory.METHOD_PASSWORD, success=False, failure_reason__in=WRONG_PASSWORD_REASONS, created_at__gte=since)
    return base.filter(mobile=mobile).count(), (base.filter(ip_address=ip).count() if ip else 0)


def login_with_password(request, mobile, password):
    """Staff sign in with mobile + password, no OTP. Only staff accounts that have a password can use it."""
    ip = get_client_ip(request)
    by_mobile, by_ip = _password_failures(mobile, ip)
    if by_mobile >= PASSWORD_MAX_FAILURES or by_ip >= PASSWORD_MAX_FAILURES_PER_IP:
        raise ServiceError(f"Too many wrong attempts. Try again in {PASSWORD_LOCK_MINUTES} minutes, or log in with OTP.", 429, locked=True)

    user = User.objects.filter(contact_number=mobile).first()
    if user is None or user.role != User.ROLE_STAFF:
        # Same work and the same answer as a wrong password, so this page does not reveal who is registered.
        check_password(password, _dummy_hash())
        _log_login(request, mobile, user=user, success=False, reason='Unknown account', method=LoginHistory.METHOD_PASSWORD)
        raise ServiceError(GENERIC_PASSWORD_ERROR, 400)
    if not user.has_usable_password():
        raise ServiceError(
            "A password has not been set for this account. Log in with a one time password instead.", 400, password_not_set=True)
    if not user.check_password(password):
        _log_login(request, mobile, user=user, success=False, reason='Wrong password', method=LoginHistory.METHOD_PASSWORD)
        raise ServiceError(GENERIC_PASSWORD_ERROR, 400)
    if not user.is_active:
        raise ServiceError("This account is disabled. Please contact support.", 403)

    user.last_login_ip = ip
    user.save(update_fields=['last_login_ip', 'updated_at'])
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    _log_login(request, mobile, user=user, method=LoginHistory.METHOD_PASSWORD)
    ActivityLog.objects.create(
        user=user, role=user.role, action='user_login', entity_type='User', entity_id=str(user.pk),
        description='staff logged in with password', ip_address=ip, user_agent=_user_agent(request))
    return user


def serialize_session_user(user):
    return {
        'user_id': user.user_id,
        'name': user.full_name,
        'mobile': user.contact_number,
        'role': user.role,
        'profile_picture': user.profile_picture.url if user.profile_picture else None,
        'home_url': home_url_for(user),
    }


# ---------------------------------------------------------------------------
# Customer app passcode
# ---------------------------------------------------------------------------
PASSCODE_SESSION_KEY = 'passcode_verified'
PASSCODE_MAX_ATTEMPTS = 5
PASSCODE_LOCK_MINUTES = 15


# def safe_next_url(request, next_url, default):
#     """Only same-site relative paths are allowed as a redirect target."""
#     ok = bool(next_url) and next_url.startswith('/') and not next_url.startswith('//') \
#         and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()})
#     return next_url if ok else default


def safe_next_url(request, next_url, default, user_id=""):
    ok = bool(next_url) and next_url.startswith('/') and not next_url.startswith('//') \
        and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()})

    url = next_url if ok else default
    return f"{url}{'&' if '?' in url else '?'}{urlencode({'user_id': user_id})}"

def mark_passcode_verified(request, user):
    request.session[PASSCODE_SESSION_KEY] = {'uid': user.pk, 'at': int(time.time())}


def clear_passcode_verified(request):
    request.session.pop(PASSCODE_SESSION_KEY, None)


def is_passcode_verified(request, user, touch=True):
    """True when this session verified the passcode for this user recently (sliding idle window)."""
    state = request.session.get(PASSCODE_SESSION_KEY)
    if not state or state.get('uid') != user.pk:
        return False
    now = int(time.time())
    if now - state.get('at', 0) > settings.PASSCODE_IDLE_MINUTES * 60:
        clear_passcode_verified(request)
        return False
    if touch and now - state['at'] > 60:
        state['at'] = now
        request.session[PASSCODE_SESSION_KEY] = state
    return True


def needs_passcode(user):
    return user.is_authenticated and user.role == User.ROLE_CUSTOMER


def set_new_passcode(request, user, passcode, confirm):
    if user.has_passcode:
        raise ServiceError("A passcode is already set. Use Forgot passcode to reset it.", 400)
    if passcode != confirm:
        raise ServiceError("The two passcodes do not match.", 400)
    try:
        user.set_passcode(passcode)
    except ValueError:
        raise ServiceError("Passcode must be exactly 4 digits.", 400)
    user.save(update_fields=['passcode_hash', 'passcode_set_at', 'passcode_failed_attempts',
                             'passcode_locked_until', 'updated_at'])
    mark_passcode_verified(request, user)
    ActivityLog.objects.create(
        user=user, role=user.role, action='passcode_set', entity_type='User', entity_id=str(user.pk),
        description='Customer created an app passcode', ip_address=get_client_ip(request),
        user_agent=_user_agent(request))


def verify_user_passcode(request, user, passcode):
    if not user.has_passcode:
        raise ServiceError("Create a passcode first.", 400, setup_required=True)
    if user.is_passcode_locked:
        minutes = max(int((user.passcode_locked_until - timezone.now()).total_seconds() // 60) + 1, 1)
        raise ServiceError(f"Too many wrong attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}, "
                           "or use Forgot passcode.", 429, locked=True)

    if not user.check_passcode(passcode):
        user.passcode_failed_attempts += 1
        left = PASSCODE_MAX_ATTEMPTS - user.passcode_failed_attempts
        if left <= 0:
            user.passcode_locked_until = timezone.now() + timedelta(minutes=PASSCODE_LOCK_MINUTES)
            user.passcode_failed_attempts = 0
        user.save(update_fields=['passcode_failed_attempts', 'passcode_locked_until', 'updated_at'])
        _log_login(request, user.contact_number, user=user, success=False, reason='Wrong passcode',
                   method=LoginHistory.METHOD_PASSCODE)
        if left <= 0:
            raise ServiceError(f"Too many wrong attempts. Locked for {PASSCODE_LOCK_MINUTES} minutes.", 429, locked=True)
        raise ServiceError(f"Incorrect passcode. {left} attempt{'s' if left != 1 else ''} left.", 400, attempts_left=left)

    if user.passcode_failed_attempts or user.passcode_locked_until:
        user.passcode_failed_attempts = 0
        user.passcode_locked_until = None
        user.save(update_fields=['passcode_failed_attempts', 'passcode_locked_until', 'updated_at'])
    mark_passcode_verified(request, user)
    _log_login(request, user.contact_number, user=user, method=LoginHistory.METHOD_PASSCODE)
