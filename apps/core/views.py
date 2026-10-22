"""
Core System Views, Landing Page, and Error Handlers
"""

from django.shortcuts import render
from django.conf import settings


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
    """Custom 403 Forbidden Error Handler."""
    return render(request, 'errors/403.html', status=403)


def page_not_found_view(request, exception=None):
    """Custom 404 Not Found Error Handler."""
    return render(request, 'errors/404.html', status=404)


def server_error_view(request):
    """Custom 500 Internal Server Error Handler."""
    return render(request, 'errors/500.html', status=500)
