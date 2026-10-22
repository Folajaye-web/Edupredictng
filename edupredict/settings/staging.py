"""
EduPredict - Staging Environment Django Settings

Designed for staging deployment verification, pre-production acceptance testing,
and integration with hosted PostgreSQL databases behind reverse proxies (e.g. Cloud Run, GKE).
"""

from .base import *

# In staging, DEBUG must default to False unless explicitly toggled for controlled troubleshooting
DEBUG = os.environ.get('DEBUG', 'False').lower() in ('true', '1', 'yes')

# Reverse Proxy SSL Header Configuration (standard for GCP Cloud Run, AWS ALB, Nginx)
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Cookie Security
SESSION_COOKIE_SECURE = os.environ.get('SESSION_COOKIE_SECURE', 'True').lower() in ('true', '1', 'yes')
CSRF_COOKIE_SECURE = os.environ.get('CSRF_COOKIE_SECURE', 'True').lower() in ('true', '1', 'yes')

# Browser Security Headers
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True

# SSL Redirect (configurable based on whether SSL is terminated at edge load balancer)
SECURE_SSL_REDIRECT = os.environ.get('SECURE_SSL_REDIRECT', 'False').lower() in ('true', '1', 'yes')

# Static Files: WhiteNoise compressed manifest for production-like asset serving
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'
