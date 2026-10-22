"""
EduPredict Main URL Configuration
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from apps.schools.views import dashboard_dispatch_view

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('apps.core.urls', namespace='core')),
    path('accounts/', include('apps.accounts.urls', namespace='accounts')),
    path('schools/', include('apps.schools.urls', namespace='schools')),
    path('academics/', include('apps.academics.urls', namespace='academics')),
    path('grading/', include('apps.grading.urls', namespace='grading')),
    path('dashboard/', dashboard_dispatch_view, name='dashboard'),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATICFILES_DIRS[0])

# Custom error handlers
handler403 = 'apps.core.views.permission_denied_view'
handler404 = 'apps.core.views.page_not_found_view'
handler500 = 'apps.core.views.server_error_view'
