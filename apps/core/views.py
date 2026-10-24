"""
Core System Views, Landing Page, and Error Handlers
"""

from django.shortcuts import render
from django.conf import settings
from apps.schools.permissions import get_user_primary_membership


def home_view(request):
    """
    Main landing view for EduPredict presenting the 4-dashboard architecture,
    system status, active user session, and quick navigational links.
    """
    context = {
        'page_title': 'EduPredict - School Performance Management System',
        'is_debug': settings.DEBUG,
        'user': request.user,
    }
    return render(request, 'home.html', context)


def permission_denied_view(request, exception=None):
    """
    Custom 403 Forbidden Error Handler.
    Provides clear context on role-based isolation boundaries and guidance on accessing the user's dashboard.
    """
    membership = get_user_primary_membership(request.user) if request.user.is_authenticated else None
    context = {
        'page_title': 'Access Denied (403) - EduPredict',
        'exception_message': str(exception) if exception else None,
        'user': request.user,
        'membership': membership,
    }
    return render(request, 'errors/403.html', context, status=403)


def csrf_failure_view(request, reason=""):
    """
    Custom CSRF Failure View.
    Handles CSRF token mismatches or cookie delivery issues (common in third-party iframes)
    with clear explanations and one-click recovery actions.
    """
    context = {
        'page_title': 'Security Verification (CSRF) - EduPredict',
        'reason': reason,
        'referer': request.headers.get('Referer', '/'),
    }
    return render(request, 'errors/csrf_failure.html', context, status=403)


def page_not_found_view(request, exception=None):
    """Custom 404 Not Found Error Handler."""
    return render(request, 'errors/404.html', {'page_title': 'Page Not Found (404)'}, status=404)


def server_error_view(request):
    """Custom 500 Internal Server Error Handler."""
    return render(request, 'errors/500.html', {'page_title': 'Server Error (500)'}, status=500)
