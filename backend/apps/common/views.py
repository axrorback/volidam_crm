from __future__ import annotations

import hmac

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse


def health_live(request):
    return JsonResponse({"status": "ok"})


def health_ready(request):
    """Readiness probe. Details are only shown with a valid X-Health-Token."""
    checks = {}
    ok = True
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
        ok = False
    try:
        cache.set("health:ping", "1", 5)
        checks["cache"] = "ok" if cache.get("health:ping") == "1" else "error"
    except Exception:
        checks["cache"] = "error"
    ok = ok and checks["cache"] == "ok"
    token = request.headers.get("X-Health-Token", "")
    expose = bool(settings.HEALTH_CHECK_TOKEN) and hmac.compare_digest(token, settings.HEALTH_CHECK_TOKEN)
    body = {"status": "ok" if ok else "degraded"}
    if expose:
        body["checks"] = checks
    return JsonResponse(body, status=200 if ok else 503)
