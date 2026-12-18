"""
WSGI entry point, used by Gunicorn (Render, Railway, your own server) and by Vercel's Python runtime
(Vercel reads WSGI_APPLICATION = "config.wsgi.application" from config/settings.py).
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()
# Some Python hosts look for a variable called "app".
app = application
