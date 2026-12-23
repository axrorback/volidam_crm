from __future__ import annotations

import hmac

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from drf_spectacular.utils import extend_schema
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import SystemSettings


class PublicConfigView(APIView):
    """What a client needs before login: prices, limits and usable payment methods."""

    authentication_classes: list = []
    permission_classes = [permissions.AllowAny]

    @extend_schema(tags=["config"], responses=None)
    def get(self, request):
        from apps.payments.services import click_available

        s = SystemSettings.load()
        return Response({
            "currency": s.currency,
            "delivery_fee": str(s.delivery_fee),
            "free_delivery_threshold": str(s.free_delivery_threshold),
            "min_order_amount": str(s.min_order_amount),
            "payment_methods": ["CASH", "CLICK"] if click_available() else ["CASH"],
            "support_phone": s.support_phone,
            "delivery_photo_required": s.delivery_photo_required,
            "delivery_location_required": s.delivery_location_required,
        })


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
