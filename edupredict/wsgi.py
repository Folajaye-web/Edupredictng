"""
WSGI config for EduPredict project.
"""

import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'edupredict.settings.development')

application = get_wsgi_application()
