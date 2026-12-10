"""
EduPredict - Base Django Settings

Shared configuration across development, testing, and production environments.
"""

from pathlib import Path
import os
import urllib.parse
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Load environment variables from .env file
load_dotenv(BASE_DIR / '.env')

# Security Settings
SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY or SECRET_KEY == 'MY_SECRET_KEY':
    # Development-only fallback; production.py refuses to start with this key.
    SECRET_KEY = 'django-insecure-edupredict-change-me-in-production-environments-key'

DEBUG = os.environ.get('DEBUG', 'True').lower() in ('true', '1', 'yes')

env_allowed_hosts = [
    host.strip()
    for host in os.environ.get('ALLOWED_HOSTS', '').split(',')
    if host.strip()
]
# Wildcard '*' is intentionally not included; add extra hosts via the ALLOWED_HOSTS env var.
ALLOWED_HOSTS = list(dict.fromkeys([
    'localhost',
    '127.0.0.1',
    '0.0.0.0',
    '.run.app',
    '.onrender.com',
    '.aistudio.google',
    'testserver',
] + env_allowed_hosts))

# Support SSL termination when hosted behind Cloud Run / GFE reverse proxy
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Cookie & CSRF settings for cross-site iframe compatibility (AI Studio & Cloud Run)
CSRF_COOKIE_SAMESITE = 'None'
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SAMESITE = 'None'
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = False
CSRF_FAILURE_VIEW = 'apps.core.views.csrf_failure_view'

# CSRF Trusted Origins (needed for Cloud Run & AI Studio preview domains)
CSRF_TRUSTED_ORIGINS = [
    'https://*.run.app',
    'https://*.europe-west2.run.app',
    'https://*.europe-west1.run.app',
    'https://*.us-central1.run.app',
    'https://*.aistudio.google',
    'https://*.onrender.com',
    'http://localhost:3000',
    'http://127.0.0.1:3000',
    'http://0.0.0.0:3000',
    'http://localhost',
    'http://127.0.0.1',
]
app_url = os.environ.get('APP_URL')
if app_url and app_url.startswith(('http://', 'https://')):
    parsed_app_url = urllib.parse.urlparse(app_url)
    origin = f"{parsed_app_url.scheme}://{parsed_app_url.netloc}"
    if origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(origin)

extra_csrf = os.environ.get('CSRF_TRUSTED_ORIGINS')
if extra_csrf:
    for o in extra_csrf.split(','):
        o_clean = o.strip()
        if o_clean and o_clean not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(o_clean)

# Application definition
INSTALLED_APPS = [
    # Custom User model app MUST come before django.contrib.auth/admin
    'apps.accounts',
    'apps.schools',
    'apps.academics',
    'apps.grading',
    'apps.core',

    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'edupredict.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'apps.schools.context_processors.school_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'edupredict.wsgi.application'
ASGI_APPLICATION = 'edupredict.asgi.application'

import socket

# Database Configuration
def parse_database_url(url: str):
    """Parse standard database connection URLs (PostgreSQL or SQLite)."""
    if not url or url.startswith('sqlite'):
        sqlite_path = url.replace('sqlite:///', '').replace('sqlite://', '') if url else 'db.sqlite3'
        if not sqlite_path:
            sqlite_path = 'db.sqlite3'
        return {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / sqlite_path if not os.path.isabs(sqlite_path) else sqlite_path,
        }

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme in ('postgres', 'postgresql', 'pgsql'):
        host = parsed.hostname or 'localhost'

        # Test if the host already resolves directly (e.g. inside Render's internal private network)
        resolves_directly = False
        try:
            socket.setdefaulttimeout(1.5)
            socket.gethostbyname(host)
            resolves_directly = True
        except Exception:
            resolves_directly = False
        finally:
            socket.setdefaulttimeout(None)

        # Only if the host does NOT resolve directly and looks like an internal Render hostname (e.g. dpg-xxxxxx-a),
        # try appending known Render external Postgres regions to reach it from external environments (e.g. dev/preview)
        if not resolves_directly and host.startswith('dpg-') and '.' not in host:
            render_regions = [
                'oregon-postgres.render.com',
                'frankfurt-postgres.render.com',
                'ohio-postgres.render.com',
                'singapore-postgres.render.com',
                'virginia-postgres.render.com',
            ]
            resolved_host = None
            for region in render_regions:
                candidate = f"{host}.{region}"
                try:
                    socket.setdefaulttimeout(1.0)
                    socket.gethostbyname(candidate)
                    resolved_host = candidate
                    break
                except Exception:
                    continue
                finally:
                    socket.setdefaulttimeout(None)
            host = resolved_host or host

        # Determine SSL mode: default to require for external remote/cloud hosts with a domain dot,
        # but avoid forcing require on internal Render network hostnames where SSL might not be enabled
        query_params = urllib.parse.parse_qs(parsed.query)
        sslmode = query_params.get('sslmode', [None])[0]
        if not sslmode and ('.' in host and host not in ('localhost', '127.0.0.1')):
            sslmode = 'require'

        db_config = {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': parsed.path.lstrip('/'),
            'USER': urllib.parse.unquote(parsed.username or ''),
            'PASSWORD': urllib.parse.unquote(parsed.password or ''),
            'HOST': host,
            'PORT': parsed.port or 5432,
            'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', '60')),
        }
        if sslmode:
            db_config['OPTIONS'] = {'sslmode': sslmode}

        return db_config

    # Fallback to SQLite
    return {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }

import sys
TESTING = 'test' in sys.argv
if TESTING:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': ':memory:',
        }
    }
else:
    DATABASE_URL = os.environ.get('DATABASE_URL', 'sqlite:///db.sqlite3')
    DATABASES = {
        'default': parse_database_url(DATABASE_URL)
    }

# Custom User Model
AUTH_USER_MODEL = 'accounts.CustomUser'

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 8},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Authentication URLs
LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'schools:dashboard_dispatch'
LOGOUT_REDIRECT_URL = 'accounts:login'

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [
    BASE_DIR / 'static',
]

# WhiteNoise storage for static asset caching (compression without fragile hash manifests)
STATICFILES_STORAGE = 'whitenoise.storage.CompressedStaticFilesStorage'
WHITENOISE_MANIFEST_STRICT = False

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Django Messages Styling Mapping to Tailwind CSS classes
from django.contrib.messages import constants as messages
MESSAGE_TAGS = {
    messages.DEBUG: 'bg-slate-100 text-slate-800 border-slate-300',
    messages.INFO: 'bg-sky-50 text-sky-800 border-sky-300',
    messages.SUCCESS: 'bg-emerald-50 text-emerald-800 border-emerald-300',
    messages.WARNING: 'bg-amber-50 text-amber-800 border-amber-300',
    messages.ERROR: 'bg-rose-50 text-rose-800 border-rose-300',
}

# Block framing by other sites (clickjacking protection).
# development.py relaxes this for the AI Studio preview iframe.
X_FRAME_OPTIONS = 'SAMEORIGIN'
