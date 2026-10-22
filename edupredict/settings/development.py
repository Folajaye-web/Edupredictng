"""
EduPredict - Development Settings
"""

from .base import *

DEBUG = True

# In development, Whitenoise can serve static files uncompressed for fast reload
STATICFILES_STORAGE = 'django.contrib.staticfiles.storage.StaticFilesStorage'

# Allow local frame embedding
X_FRAME_OPTIONS = 'ALLOWALL'

# Accelerated password hasher during automated testing
import sys
if 'test' in sys.argv:
    PASSWORD_HASHERS = [
        'django.contrib.auth.hashers.MD5PasswordHasher',
    ]
