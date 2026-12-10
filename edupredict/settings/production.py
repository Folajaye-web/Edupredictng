"""
EduPredict - Production Settings
"""

from django.core.exceptions import ImproperlyConfigured

from .base import *

DEBUG = False

# --- Secret key: refuse to start with a missing or placeholder key ---
_secret = os.environ.get('SECRET_KEY', '')
if not _secret or 'insecure' in _secret or _secret == 'MY_SECRET_KEY':
    raise ImproperlyConfigured(
        'Set a unique SECRET_KEY environment variable for production '
        '(placeholder / "insecure" keys are rejected).'
    )
SECRET_KEY = _secret

# --- Hosts: explicit allowlist only, never '*' ---
ALLOWED_HOSTS = [h for h in ALLOWED_HOSTS if h != '*']
if 'edupredictng.onrender.com' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append('edupredictng.onrender.com')

# --- HTTPS & cookies (first-party site, no iframe embedding) ---
SECURE_SSL_REDIRECT = os.environ.get('SECURE_SSL_REDIRECT', 'True').lower() in ('true', '1', 'yes')
SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '3600'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'

# Production Static Files Compression (no fragile hash manifests)
STATICFILES_STORAGE = 'whitenoise.storage.CompressedStaticFilesStorage'
WHITENOISE_MANIFEST_STRICT = False

# Log errors to stdout so they show up in Render logs
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': 'WARNING'},
    'loggers': {
        'django': {'handlers': ['console'], 'level': os.environ.get('DJANGO_LOG_LEVEL', 'INFO'), 'propagate': False},
    },
}
