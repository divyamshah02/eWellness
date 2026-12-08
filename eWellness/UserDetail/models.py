from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone

from utils.helpers import generate_reference
from utils.models import BaseModel
from utils.validators import mobile_validator, pincode_validator


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, contact_number, password, **extra_fields):
        if not contact_number:
            raise ValueError("contact_number is required")
        user = self.model(contact_number=contact_number, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, contact_number, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        extra_fields.setdefault('role', User.ROLE_CUSTOMER)
        return self._create_user(contact_number, password, **extra_fields)

    def create_superuser(self, contact_number, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', User.ROLE_STAFF)
        return self._create_user(contact_number, password, **extra_fields)


class User(AbstractUser):
    """Single user table. A user has exactly ONE role: customer, vendor or staff.
    Login is by mobile number + OTP, so the mobile number is the username."""

    ROLE_CUSTOMER = 'customer'
    ROLE_VENDOR = 'vendor'
    ROLE_STAFF = 'staff'
    ROLE_CHOICES = [
        (ROLE_CUSTOMER, 'Customer'),
        (ROLE_VENDOR, 'Vendor'),
        (ROLE_STAFF, 'Staff'),
    ]

    username = None
    user_id = models.CharField(max_length=30, unique=True, editable=False, blank=True)
    contact_number = models.CharField(max_length=15, unique=True, validators=[mobile_validator])
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_CUSTOMER, db_index=True)

    profile_picture = models.ImageField(upload_to='profile_pictures/', null=True, blank=True)
    is_mobile_verified = models.BooleanField(default=False)

    # 4 digit application passcode (stored hashed, never in plain text)
    passcode_hash = models.CharField(max_length=128, blank=True)
    passcode_set_at = models.DateTimeField(null=True, blank=True)
    passcode_failed_attempts = models.PositiveSmallIntegerField(default=0)
    passcode_locked_until = models.DateTimeField(null=True, blank=True)

    # Push notification token sent by the Flutter app for this user's device
    device_id = models.CharField(max_length=512, blank=True)

    last_login_ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = 'contact_number'
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.full_name or self.contact_number} ({self.role})"

    def save(self, *args, **kwargs):
        if not self.user_id:
            self.user_id = generate_reference('EWU', 7)
        super().save(*args, **kwargs)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    # ---- passcode helpers ----
    @property
    def has_passcode(self):
        return bool(self.passcode_hash)

    def set_passcode(self, raw_passcode):
        raw_passcode = str(raw_passcode)
        if not (raw_passcode.isdigit() and len(raw_passcode) == 4):
            raise ValueError("Passcode must be exactly 4 digits.")
        self.passcode_hash = make_password(raw_passcode)
        self.passcode_set_at = timezone.now()
        self.passcode_failed_attempts = 0
        self.passcode_locked_until = None

    def check_passcode(self, raw_passcode):
        return bool(self.passcode_hash) and check_password(str(raw_passcode), self.passcode_hash)

    @property
    def is_passcode_locked(self):
        return bool(self.passcode_locked_until and self.passcode_locked_until > timezone.now())


class OTPVerification(models.Model):
    PURPOSE_LOGIN = 'login'
    PURPOSE_REGISTER = 'register'
    PURPOSE_PASSCODE_RESET = 'passcode_reset'
    PURPOSE_CHOICES = [
        (PURPOSE_LOGIN, 'Login'),
        (PURPOSE_REGISTER, 'Registration'),
        (PURPOSE_PASSCODE_RESET, 'Passcode reset'),
    ]

    mobile = models.CharField(max_length=15, db_index=True)
    otp = models.CharField(max_length=6)
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES, default=PURPOSE_LOGIN)
    is_verified = models.BooleanField(default=False)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'OTP verification'
        verbose_name_plural = 'OTP verifications'

    def __str__(self):
        return f"{self.mobile} - {self.otp}"

    @property
    def is_expired(self):
        return self.expires_at < timezone.now()


class LoginHistory(models.Model):
    METHOD_OTP = 'otp'
    METHOD_PASSCODE = 'passcode'
    METHOD_PAYMENT_LINK = 'payment_link'
    METHOD_PASSWORD = 'password'
    METHOD_CHOICES = [
        (METHOD_OTP, 'Mobile OTP'),
        (METHOD_PASSWORD, 'Admin password'),
        (METHOD_PASSCODE, 'App passcode'),
        (METHOD_PAYMENT_LINK, 'Payment link'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='login_history')
    mobile = models.CharField(max_length=15, blank=True)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default=METHOD_OTP)
    success = models.BooleanField(default=True)
    failure_reason = models.CharField(max_length=200, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Login history'

    def __str__(self):
        return f"{self.mobile} {self.method} {'OK' if self.success else 'FAILED'}"


class CustomerProfile(BaseModel):
    SOURCE_STAFF = 'staff_created'
    SOURCE_SELF = 'self_registered'
    SOURCE_BULK = 'bulk_upload'
    SOURCE_CHOICES = [
        (SOURCE_STAFF, 'Ericson staff created'),
        (SOURCE_SELF, 'Self registered'),
        (SOURCE_BULK, 'Bulk upload'),
    ]
    GENDER_CHOICES = [('male', 'Male'), ('female', 'Female'), ('other', 'Other')]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='customer_profile')

    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, blank=True)

    customer_id = models.CharField(max_length=50, blank=True, db_index=True, help_text="Customer ID, where applicable")
    employee_id = models.CharField(max_length=50, blank=True, db_index=True)
    policy_number = models.CharField(max_length=60, blank=True, db_index=True)

    address_line = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    pincode = models.CharField(max_length=6, blank=True, validators=[pincode_validator])

    registration_source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default=SOURCE_SELF)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    branch = models.ForeignKey('Core.Branch', null=True, blank=True, on_delete=models.SET_NULL, related_name='customers')

    # Staff created customers are flagged so the app asks for the remaining details on first login.
    profile_completed = models.BooleanField(default=False)
    profile_completed_at = models.DateTimeField(null=True, blank=True)

    # Verification (needed for self registered customers when the platform setting is ON)
    is_verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    verified_at = models.DateTimeField(null=True, blank=True)

    # App invite (WhatsApp link) sent by staff
    invite_sent_at = models.DateTimeField(null=True, blank=True)
    internal_notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['registration_source', 'is_verified'])]

    def __str__(self):
        return f"Customer: {self.user}"

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        today = timezone.localdate()
        return today.year - self.date_of_birth.year - (
            (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))


class StaffProfile(BaseModel):
    ROLE_HOD = 'hod'
    ROLE_MANAGER = 'manager'
    ROLE_EXECUTIVE = 'executive'
    STAFF_ROLE_CHOICES = [
        (ROLE_HOD, 'HOD'),
        (ROLE_MANAGER, 'Manager'),
        (ROLE_EXECUTIVE, 'Executive'),
    ]

    PERM_CUSTOMERS = 'manage_customers'
    PERM_VENDORS = 'manage_vendors'
    PERM_APPOINTMENTS = 'manage_appointments'
    PERM_FINANCE = 'view_finance'
    PERM_REPORT_FILES = 'view_report_files'
    PERM_REPORT_STATUS = 'view_report_status'
    PERM_EVENTS = 'manage_events'
    PERM_API_ACCESS = 'manage_api_access'
    PERM_SETTINGS = 'manage_settings'
    PERM_STAFF = 'manage_staff'

    # Executives see report availability status but never the actual report files.
    ROLE_DEFAULT_PERMISSIONS = {
        ROLE_HOD: {
            PERM_CUSTOMERS: True, PERM_VENDORS: True, PERM_APPOINTMENTS: True, PERM_FINANCE: True,
            PERM_REPORT_FILES: True, PERM_REPORT_STATUS: True, PERM_EVENTS: True, PERM_API_ACCESS: True,
            PERM_SETTINGS: True, PERM_STAFF: True,
        },
        ROLE_MANAGER: {
            PERM_CUSTOMERS: True, PERM_VENDORS: True, PERM_APPOINTMENTS: True, PERM_FINANCE: True,
            PERM_REPORT_FILES: True, PERM_REPORT_STATUS: True, PERM_EVENTS: True, PERM_API_ACCESS: False,
            PERM_SETTINGS: False, PERM_STAFF: False,
        },
        ROLE_EXECUTIVE: {
            PERM_CUSTOMERS: True, PERM_VENDORS: False, PERM_APPOINTMENTS: True, PERM_FINANCE: False,
            PERM_REPORT_FILES: False, PERM_REPORT_STATUS: True, PERM_EVENTS: False, PERM_API_ACCESS: False,
            PERM_SETTINGS: False, PERM_STAFF: False,
        },
    }

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='staff_profile')
    staff_role = models.CharField(max_length=20, choices=STAFF_ROLE_CHOICES, default=ROLE_EXECUTIVE, db_index=True)
    employee_code = models.CharField(max_length=50, blank=True, db_index=True)
    designation = models.CharField(max_length=100, blank=True)
    department = models.CharField(max_length=100, blank=True)
    branch = models.ForeignKey('Core.Branch', null=True, blank=True, on_delete=models.SET_NULL, related_name='staff')

    # Optional restriction by branch / region
    restrict_to_assigned_branches = models.BooleanField(
        default=False, help_text="ON: staff only sees customers / appointments of the assigned branches.")
    assigned_branches = models.ManyToManyField('Core.Branch', blank=True, related_name='assigned_staff')

    # Per staff overrides on top of the role defaults, e.g. {"view_finance": true}
    custom_permissions = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['user__first_name']

    def __str__(self):
        return f"{self.user.full_name or self.user.contact_number} - {self.get_staff_role_display()}"

    def has_permission(self, code):
        if code in self.custom_permissions:
            return bool(self.custom_permissions[code])
        return self.ROLE_DEFAULT_PERMISSIONS.get(self.staff_role, {}).get(code, False)

    @property
    def permissions(self):
        defaults = dict(self.ROLE_DEFAULT_PERMISSIONS.get(self.staff_role, {}))
        defaults.update({k: bool(v) for k, v in self.custom_permissions.items()})
        return defaults
