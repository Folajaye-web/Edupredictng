"""
EduPredict - Development Settings
"""

from .base import *

DEBUG = True

# In development, Whitenoise can serve static files uncompressed for fast reload
STATICFILES_STORAGE = 'django.contrib.staticfiles.storage.StaticFilesStorage'

# Cookies: plain HTTP localhost needs non-Secure, SameSite=Lax cookies.
# Set IFRAME_PREVIEW=True when running inside the AI Studio / Cloud Run preview
# iframe (HTTPS), which needs SameSite=None + Secure cookies and framing allowed.
IFRAME_PREVIEW = os.environ.get('IFRAME_PREVIEW', 'False').lower() in ('true', '1', 'yes')
if IFRAME_PREVIEW:
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = 'None'
    X_FRAME_OPTIONS = 'ALLOWALL'
else:
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False
    SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = 'Lax'

# Accelerated password hasher during automated testing
import sys
if 'test' in sys.argv:
    PASSWORD_HASHERS = [
        'django.contrib.auth.hashers.MD5PasswordHasher',
    ]
