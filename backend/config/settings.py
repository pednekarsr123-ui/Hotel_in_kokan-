
from pathlib import Path
from decouple import config, Csv
from django.core.exceptions import ImproperlyConfigured
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = config("DEBUG", default=False, cast=bool)
SECRET_KEY = config("SECRET_KEY", default="").strip()

if not SECRET_KEY:
    if DEBUG:
        # Local-only fallback. Production must always provide a unique key.
        SECRET_KEY = "unsafe-development-key-change-this"
    else:
        raise ImproperlyConfigured(
            "SECRET_KEY must be configured when DEBUG=False."
        )

if not DEBUG and SECRET_KEY == "unsafe-development-key-change-this":
    raise ImproperlyConfigured(
        "The development SECRET_KEY cannot be used in production."
    )

ALLOWED_HOSTS = config(
    "ALLOWED_HOSTS",
    default="127.0.0.1,localhost",
    cast=Csv(),
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "apps.accounts",
    "apps.hotels",
    "apps.destinations",
    "apps.packages",
    "apps.activities",
    "apps.bookings.apps.BookingsConfig",
    "apps.blogs",
    "apps.partners",
    "apps.reviews",
    "apps.waterpark.apps.WaterparkConfig",
    "apps.weddinghall.apps.WeddingHallConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.SecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASE_URL = config("DATABASE_URL", default="")

if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=600,
            ssl_require=not DEBUG
        )
    }
elif config("DB_ENGINE", default="postgres") == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": config("DB_NAME"),
            "USER": config("DB_USER"),
            "PASSWORD": config("DB_PASSWORD"),
            "HOST": config("DB_HOST", default="localhost"),
            "PORT": config("DB_PORT", default="5432"),
            "CONN_MAX_AGE": 60,
        }
    }

AUTH_USER_MODEL = "accounts.User"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"
    },
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = config(
    "FRONTEND_ORIGIN",
    default="http://localhost:5173,http://127.0.0.1:5173",
    cast=Csv(),
)

CSRF_TRUSTED_ORIGINS = config(
    "CSRF_TRUSTED_ORIGINS",
    default=",".join(CORS_ALLOWED_ORIGINS),
    cast=Csv(),
)

CORS_ALLOWED_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
CORS_ALLOWED_HEADERS = [
    "accept",
    "authorization",
    "content-type",
    "x-csrftoken",
    "x-requested-with",
]
CORS_ALLOW_CREDENTIALS = True

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.AllowAny",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "200/hour",
        "user": "2000/hour",
        "login": "5/hour",
        "register": "3/hour",
        "password_reset": "5/hour",
        "partner_enquiry": "5/hour",
    },
    "EXCEPTION_HANDLER": "config.exceptions.custom_exception_handler",
}

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = config("SESSION_COOKIE_SAMESITE", default="Lax")
CSRF_COOKIE_SAMESITE = config("CSRF_COOKIE_SAMESITE", default="Lax")
CSRF_COOKIE_HTTPONLY = False

SESSION_COOKIE_DOMAIN = None
CSRF_COOKIE_DOMAIN = None

SESSION_COOKIE_SECURE = config("SESSION_COOKIE_SECURE", default=not DEBUG, cast=bool)
CSRF_COOKIE_SECURE = config("CSRF_COOKIE_SECURE", default=not DEBUG, cast=bool)
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SECURE_BROWSER_XSS_FILTER = True

SECURE_SSL_REDIRECT = config("SECURE_SSL_REDIRECT", default=not DEBUG, cast=bool)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = config(
    "SECURE_HSTS_SECONDS",
    default=0 if DEBUG else 31536000,
    cast=int,
)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# Razorpay credentials are separated by mode. Legacy variables remain as
# test-mode fallbacks so existing local environments keep working.
RAZORPAY_TEST_MODE = config(
    "RAZORPAY_TEST_MODE",
    default=True,
    cast=bool,
)
RAZORPAY_LIVE_ENABLED = config(
    "RAZORPAY_LIVE_ENABLED",
    default=False,
    cast=bool,
)
RAZORPAY_TEST_KEY_ID = config(
    "RAZORPAY_TEST_KEY_ID",
    default=config("RAZORPAY_KEY_ID", default=""),
)
RAZORPAY_TEST_KEY_SECRET = config(
    "RAZORPAY_TEST_KEY_SECRET",
    default=config("RAZORPAY_KEY_SECRET", default=""),
)
RAZORPAY_TEST_WEBHOOK_SECRET = config(
    "RAZORPAY_TEST_WEBHOOK_SECRET",
    default=config("RAZORPAY_WEBHOOK_SECRET", default=""),
)
RAZORPAY_LIVE_KEY_ID = config("RAZORPAY_LIVE_KEY_ID", default="")
RAZORPAY_LIVE_KEY_SECRET = config("RAZORPAY_LIVE_KEY_SECRET", default="")
RAZORPAY_LIVE_WEBHOOK_SECRET = config(
    "RAZORPAY_LIVE_WEBHOOK_SECRET",
    default="",
)

# Backward-compatible aliases for older integrations. New payment code uses
# mode-specific settings above.
RAZORPAY_KEY_ID = RAZORPAY_TEST_KEY_ID
RAZORPAY_KEY_SECRET = RAZORPAY_TEST_KEY_SECRET
RAZORPAY_WEBHOOK_SECRET = RAZORPAY_TEST_WEBHOOK_SECRET

# Merchant-specific Razorpay credentials. Rajgad never falls back to Konkan keys.
RAZORPAY_KONKAN_TEST_KEY_ID = config(
    "RAZORPAY_KONKAN_TEST_KEY_ID", default=RAZORPAY_TEST_KEY_ID
)
RAZORPAY_KONKAN_TEST_KEY_SECRET = config(
    "RAZORPAY_KONKAN_TEST_KEY_SECRET", default=RAZORPAY_TEST_KEY_SECRET
)
RAZORPAY_KONKAN_TEST_WEBHOOK_SECRET = config(
    "RAZORPAY_KONKAN_TEST_WEBHOOK_SECRET", default=RAZORPAY_TEST_WEBHOOK_SECRET
)
RAZORPAY_KONKAN_LIVE_ENABLED = config(
    "RAZORPAY_KONKAN_LIVE_ENABLED", default=False, cast=bool
)
RAZORPAY_KONKAN_LIVE_KEY_ID = config("RAZORPAY_KONKAN_LIVE_KEY_ID", default="")
RAZORPAY_KONKAN_LIVE_KEY_SECRET = config("RAZORPAY_KONKAN_LIVE_KEY_SECRET", default="")
RAZORPAY_KONKAN_LIVE_WEBHOOK_SECRET = config(
    "RAZORPAY_KONKAN_LIVE_WEBHOOK_SECRET", default=""
)

RAZORPAY_RAJGAD_TEST_KEY_ID = config("RAZORPAY_RAJGAD_TEST_KEY_ID", default="")
RAZORPAY_RAJGAD_TEST_KEY_SECRET = config("RAZORPAY_RAJGAD_TEST_KEY_SECRET", default="")
RAZORPAY_RAJGAD_TEST_WEBHOOK_SECRET = config("RAZORPAY_RAJGAD_TEST_WEBHOOK_SECRET", default="")
RAZORPAY_RAJGAD_LIVE_ENABLED = config(
    "RAZORPAY_RAJGAD_LIVE_ENABLED", default=False, cast=bool
)
RAZORPAY_RAJGAD_LIVE_KEY_ID = config("RAZORPAY_RAJGAD_LIVE_KEY_ID", default="")
RAZORPAY_RAJGAD_LIVE_KEY_SECRET = config("RAZORPAY_RAJGAD_LIVE_KEY_SECRET", default="")
RAZORPAY_RAJGAD_LIVE_WEBHOOK_SECRET = config(
    "RAZORPAY_RAJGAD_LIVE_WEBHOOK_SECRET", default=""
)

HALL_PAYMENT_HOLD_HOURS = config("HALL_PAYMENT_HOLD_HOURS", default=24, cast=int)

BOOKING_PAYMENT_HOLD_MINUTES = config(
    "BOOKING_PAYMENT_HOLD_MINUTES",
    default=720,
    cast=int,
)


# Email configuration (Gmail SMTP)
EMAIL_BACKEND = config(
    "EMAIL_BACKEND",
    default="django.core.mail.backends.smtp.EmailBackend",
)

EMAIL_HOST = config("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_USE_TLS = config("EMAIL_USE_TLS", default=True, cast=bool)

EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")

DEFAULT_FROM_EMAIL = config(
    "DEFAULT_FROM_EMAIL",
    default="Hotel in Konkan <pednekarsr123@gmail.com>",
)

EMAIL_TIMEOUT = 20


# Send in-app booking/payment/review/refund notifications by email only after
# the operator explicitly enables and verifies the transactional mail provider.
SEND_TRANSACTIONAL_NOTIFICATION_EMAILS = config(
    "SEND_TRANSACTIONAL_NOTIFICATION_EMAILS",
    default=False,
    cast=bool,
)

# MSG91 SMS remains disabled until an authorized business representative
# completes account, sender ID and Indian DLT template setup.
SEND_TRANSACTIONAL_NOTIFICATION_SMS = config(
    "SEND_TRANSACTIONAL_NOTIFICATION_SMS", default=False, cast=bool,
)
MSG91_AUTH_KEY = config("MSG91_AUTH_KEY", default="")
MSG91_FLOW_ID = config("MSG91_FLOW_ID", default="")
MSG91_SENDER_ID = config("MSG91_SENDER_ID", default="")
MSG91_TIMEOUT = config("MSG91_TIMEOUT", default=10, cast=int)

