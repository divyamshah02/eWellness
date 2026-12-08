import os
import base64
from pathlib import Path
import dj_database_url

IS_LOCAL = True
LOCAL_DB = True

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = 'django-insecure--*+9w%wbfi0zdw04trpoqgp$7^6!v^ti^5u0%u3388aa9a(!m%'

DEBUG = IS_LOCAL

ALLOWED_HOSTS = ["*"]


def env(key, default=None):
    return os.environ.get(key, default)


def env_bool(key, default=False):
    return str(env(key, default)).lower() in ("1", "true", "yes", "on")


def base64_to_text(b64_text):
    # Decode the Base64 string back to bytes, then to text
    return base64.b64decode(b64_text.encode()).decode()


CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
if IS_LOCAL:
    # The v0 preview serves Django behind a proxy, so the browser Origin never matches the Host header.
    CSRF_TRUSTED_ORIGINS += [
        "http://localhost:3000",
        "http://localhost:8000",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:8000",
        "https://*.pythonanywhere.com",
        "https://*.vercel.run",
        "https://*.vusercontent.net",
        "https://*.v0.app",
        "https://*.v0.dev",
        "https://*.vercel.app",
    ]

USE_X_FORWARDED_HOST = env_bool("DJANGO_USE_X_FORWARDED_HOST", False)
# v0 previews and Vercel terminate HTTPS at a proxy; without this Django sees http:// and the CSRF origin check fails.
if env_bool("DJANGO_BEHIND_PROXY", True):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    'rest_framework',

    # eWellness apps
    'Core',
    'UserDetail',
    'Customer',
    'Vendor',
    'Catalog',
    'DataSync',
    'Appointment',
    'Payment',
    'Events',
    'Medical',
    'Notification',
    'Finance',
    'FrontEnd',
]

MIDDLEWARE = [
  'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'UserDetail.middleware.CustomerPasscodeMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'eWellness.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'FrontEnd' / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'eWellness.wsgi.application'


# Database
# https://docs.djangoproject.com/en/5.1/ref/settings/#databases

if IS_LOCAL:
    if LOCAL_DB:
        DATABASES = {
            'default': {
                'ENGINE': 'django.db.backends.sqlite3',
                'NAME': BASE_DIR / 'db.sqlite3',
            }
        }
    else:
        DATABASES = {
            "default": dj_database_url.config(
                default="", # DB ecternal link
                conn_max_age=600,
                ssl_require=True,
            )
        }

else:    
    DATABASES = {
        "default": dj_database_url.config(
            default=env("DATABASE_URL"),
            conn_max_age=600,
            ssl_require=True,
        )
    }

AUTH_USER_MODEL = 'UserDetail.User'

AUTH_PASSWORD_VALIDATORS = []

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'FrontEnd' / 'static']

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Medical documents, vendor documents and payout files are stored outside
# MEDIA_ROOT, so they are never served publicly. Access goes through viewsets.
PRIVATE_MEDIA_ROOT = BASE_DIR / 'private_media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ],
    'DEFAULT_PARSER_CLASSES': [
        'rest_framework.parsers.JSONParser',
        'rest_framework.parsers.MultiPartParser',
        'rest_framework.parsers.FormParser',
    ],
}

# Public push API (/api/v1/). Behind N trusted proxies the client IP is the Nth entry from the right of
# X-Forwarded-For. Set it to 0 when the app is exposed directly. HTTPS is enforced outside local development.
EXTERNAL_API_TRUSTED_PROXIES = int(env("EXTERNAL_API_TRUSTED_PROXIES", "1"))
EXTERNAL_API_REQUIRE_HTTPS = env_bool("EXTERNAL_API_REQUIRE_HTTPS", not DEBUG)

LOGIN_URL = '/login/'

SESSION_COOKIE_AGE = 60 * 60 * 24 * 30
SESSION_SAVE_EVERY_REQUEST = True

# Payment gateway (module based, Razorpay for now)
PAYMENT_GATEWAY = env("PAYMENT_GATEWAY", "razorpay")
# Temporary switch. True: real Razorpay checkout (needs the keys below). False: payments are
# skipped and the "Pay now" button confirms the booking with a simulated payment.
RAZORPAY_ENABLED = env_bool("RAZORPAY_ENABLED", False)
RAZORPAY_KEY_ID = env("RAZORPAY_KEY_ID", base64_to_text("cnpwX3Rlc3RfVHFXdFcwdUE0V3dMMno="))
RAZORPAY_KEY_SECRET = env("RAZORPAY_KEY_SECRET", base64_to_text("bzBOS1dXV3RoOW0zZ3RxM3lkTHc4bFcy"))
RAZORPAY_WEBHOOK_SECRET = env("RAZORPAY_WEBHOOK_SECRET", base64_to_text("WndtQVdyTnEyeDNOc0xJYlNRQmM2NVFJV1ctZ2NaeTZWZW5HNkJnQXI1TQ=="))

# Email notifications through Resend (booked, visited, report ready).
# Turn EMAIL_NOTIFICATIONS_ENABLED on once RESEND_API_KEY is set. While it is off nothing is sent.
EMAIL_NOTIFICATIONS_ENABLED = env_bool("EMAIL_NOTIFICATIONS_ENABLED", False)
RESEND_API_KEY = env("RESEND_API_KEY", base64_to_text("cmVfTGFWbXpkaFRfS3dEZE12QWI3WXFSQkZRcHlCNGQ1TWN1"))
RESEND_FROM_EMAIL = env("RESEND_FROM_EMAIL", "Elegance <style@shopelegancecollection.com>")

# Customer passcode gate: a verified passcode is forgotten after this many idle minutes.
PASSCODE_IDLE_MINUTES = int(env("PASSCODE_IDLE_MINUTES", 30))

# Google Maps (Places Autocomplete + Geocoding + Maps JavaScript)
GOOGLE_MAPS_API_KEY = env("GOOGLE_MAPS_API_KEY", base64_to_text("QUl6YVN5Q2lmRHZCaDluTWtrMHdiTUhqVUgxeFB4LVY1UVlMRFFF"))

# Until an SMS provider is connected the generated OTP is returned in the API response.
OTP_RETURN_IN_RESPONSE = env_bool("OTP_RETURN_IN_RESPONSE", True)

SITE_BASE_URL = env("SITE_BASE_URL", "http://localhost:8000")
SITE_BASE_URL = env("SITE_BASE_URL", "https://divyam.pythonanywhere.com")

# ---------------------------------------------------------------------------------------------
# Email look and footer. Every email (customer and partner) reads these values, so change them
# here once. Empty values are simply left out of the email. Links in emails use SITE_BASE_URL,
# so set that to the public site address before going live or the buttons will point at localhost.
# ---------------------------------------------------------------------------------------------
EMAIL_BRAND = {
    'name': env("EMAIL_BRAND_NAME", "E-Wellness"),
    'tagline': env("EMAIL_TAGLINE", "Lab tests and health check-ups at trusted care centers"),
    'logo_url': env("EMAIL_LOGO_URL", ""),          # public https image, about 160px wide. Blank shows the name as text.
    'color': env("EMAIL_BRAND_COLOR", "#070F60"),   # header, buttons and headings
    # Footer
    'legal_name': env("EMAIL_LEGAL_NAME", "E-Wellness"),
    'address': env("EMAIL_FOOTER_ADDRESS", ""),     # postal address of the company, use \n for a new line
    'website_url': env("EMAIL_WEBSITE_URL", SITE_BASE_URL),
    'support_email': env("EMAIL_SUPPORT_EMAIL", "support@ewellness.example"),
    'support_phone': env("EMAIL_SUPPORT_PHONE", ""),
    'support_hours': env("EMAIL_SUPPORT_HOURS", "Mon to Sat, 9:00 AM to 7:00 PM"),
    'footer_links': [                               # (label, url). Entries with a blank url are skipped
        ("My bookings", f"{SITE_BASE_URL}/customer/appointments/"),
        ("Terms of use", env("EMAIL_TERMS_URL", "")),
        ("Privacy policy", env("EMAIL_PRIVACY_URL", "")),
    ],
    'footer_note': "You are receiving this email because of activity on your E-Wellness account.",
    'disclaimer': "This is an automated email, please do not share it with others. E-Wellness never asks "
                  "for your password or OTP over email or phone.",
}

# Wording used inside the emails
EMAIL_ARRIVE_EARLY_MINUTES = int(env("EMAIL_ARRIVE_EARLY_MINUTES", 10))
EMAIL_REFUND_TIMELINE = env("EMAIL_REFUND_TIMELINE", "5 to 7 working days")
EMAIL_BOOKING_TIPS = [                              # shown as "Before your visit" in the booking confirmation
    "Carry a government photo ID and this booking reference.",
    "If your test needs preparation, such as fasting, confirm it with the care center before you go.",
]

# Default receiver for: python manage.py send_test_emails  (you can also pass the address on the command line)
EMAIL_TEST_RECIPIENT = env("EMAIL_TEST_RECIPIENT", "divyamshah1234@gmail.com")

