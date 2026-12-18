"""Health checks and database-outage handling.

/healthz/  "Is the application running?"  Never touches the database. Use it for uptime monitors and for
           platform health checks that should not restart the app just because the database blinked.
/readyz/   "Can it serve real pages?"  Also runs `SELECT 1` on the database. Returns 503 when the database
           cannot be reached. Used by Railway before a new deploy receives traffic.

Both answer before Django's host check and HTTPS redirect: platforms call them on an internal address over
plain HTTP (e.g. Railway uses the host healthcheck.railway.app). They only ever return {"status": ...} —
no versions, settings or error details (those go to the log).
"""
import json
import logging
import time

from django.db import DatabaseError, InterfaceError, OperationalError, connections
from django.http import HttpResponse
from django.template.loader import render_to_string

logger = logging.getLogger("apps.health")

LIVE_PATHS = {"/healthz", "/healthz/"}
READY_PATHS = {"/readyz", "/readyz/"}


def _json(payload, status=200):
    response = HttpResponse(json.dumps(payload), content_type="application/json", status=status)
    response["Cache-Control"] = "no-store"
    return response


def database_ok():
    """True when the default database answers. Errors are logged, never shown."""
    started = time.monotonic()
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        logger.exception("Health check: database is NOT reachable")
        return False, None
    return True, round((time.monotonic() - started) * 1000, 1)


class HealthCheckMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if path in LIVE_PATHS:
            return _json({"status": "ok"})
        if path in READY_PATHS:
            ok, ms = database_ok()
            if ok:
                return _json({"status": "ok", "database": "ok", "database_ms": ms})
            return _json({"status": "error", "database": "unavailable"}, status=503)
        return self.get_response(request)


class DatabaseUnavailableMiddleware:
    """A page that cannot reach the database returns a short 503 "back in a moment" page (with Retry-After)
    instead of the generic error page. The full error is still logged at ERROR level (and e-mailed to
    DJANGO_ADMINS when set) so the problem is never hidden."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not isinstance(exception, (OperationalError, InterfaceError)):
            return None
        logger.error("Database unavailable while serving %s %s", request.method, request.path,
                     exc_info=exception, extra={"status_code": 503, "request": request})
        response = HttpResponse(render_to_string("503.html"), status=503)
        response["Retry-After"] = "30"
        response["Cache-Control"] = "no-store"
        return response
