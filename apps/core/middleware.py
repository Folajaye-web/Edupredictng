"""
EduPredict Core Middleware

Includes DynamicCsrfOriginMiddleware to dynamically ensure the incoming request's
Origin and Referer are trusted by Django's CSRF verification when running in
Google Cloud Run, reverse proxies, and AI Studio iframe preview environments,
while dynamically adapting cookie security (Secure vs non-Secure) to match the
protocol of the incoming request.
"""

import urllib.parse
from django.conf import settings


class DynamicCsrfOriginMiddleware:
    """
    1. Dynamically registers request Origin/Referer into settings.CSRF_TRUSTED_ORIGINS.
    2. Dynamically adapts CSRF & Session cookie security:
       - Over HTTPS (or X-Forwarded-Proto: https): SameSite='None', Secure=True (for iframe support)
       - Over HTTP: SameSite='Lax', Secure=False (prevents browser/client from rejecting cookies on HTTP)
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # 1. Adapt cookie security based on protocol
        is_secure = request.is_secure()
        settings.CSRF_COOKIE_SECURE = is_secure
        settings.SESSION_COOKIE_SECURE = is_secure
        settings.CSRF_COOKIE_SAMESITE = 'None' if is_secure else 'Lax'
        settings.SESSION_COOKIE_SAMESITE = 'None' if is_secure else 'Lax'

        # 2. Inspect Origin header
        origin = request.headers.get('Origin')
        if origin and origin.startswith(('http://', 'https://')):
            self._ensure_trusted(origin)

        # 3. Inspect Referer header
        referer = request.headers.get('Referer')
        if referer and referer.startswith(('http://', 'https://')):
            try:
                parsed = urllib.parse.urlparse(referer)
                ref_origin = f"{parsed.scheme}://{parsed.netloc}"
                self._ensure_trusted(ref_origin)
            except Exception:
                pass

        # 4. Inspect Host header / request host
        try:
            scheme = 'https' if is_secure else 'http'
            host = request.get_host()
            if host:
                host_origin = f"{scheme}://{host}"
                self._ensure_trusted(host_origin)
        except Exception:
            pass

        return self.get_response(request)

    def _ensure_trusted(self, origin: str):
        if not hasattr(settings, 'CSRF_TRUSTED_ORIGINS') or not isinstance(settings.CSRF_TRUSTED_ORIGINS, list):
            settings.CSRF_TRUSTED_ORIGINS = list(getattr(settings, 'CSRF_TRUSTED_ORIGINS', []))

        if origin not in settings.CSRF_TRUSTED_ORIGINS:
            settings.CSRF_TRUSTED_ORIGINS.append(origin)
