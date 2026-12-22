from __future__ import annotations

import hashlib
import json
from collections.abc import Callable

from django.db import IntegrityError, transaction
from rest_framework.response import Response

from .exceptions import Conflict, ServiceError
from .models import IdempotencyRecord


def _hash(data) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def run_idempotent(request, scope: str, handler: Callable[[], Response]) -> Response:
    """Execute ``handler`` at most once per (user, scope, Idempotency-Key).

    A replay with the same key and body returns the original response. A replay
    with a different body is rejected.
    """
    key = request.headers.get("Idempotency-Key", "").strip()
    if not key or len(key) > 128:
        raise ServiceError("Idempotency-Key header (max 128 chars) is required.", "IDEMPOTENCY_KEY_REQUIRED")
    request_hash = _hash(request.data)
    try:
        with transaction.atomic():
            record = IdempotencyRecord.objects.create(
                user=request.user, scope=scope, key=key, request_hash=request_hash
            )
    except IntegrityError:
        record = IdempotencyRecord.objects.get(user=request.user, scope=scope, key=key)
        if record.request_hash != request_hash:
            raise Conflict("Idempotency-Key was already used with a different request.", "IDEMPOTENCY_KEY_REUSED") from None
        if record.response_status is None:
            raise Conflict("The original request is still being processed.", "REQUEST_IN_PROGRESS") from None
        response = Response(record.response_body, status=record.response_status)
        response["Idempotent-Replay"] = "true"
        return response

    try:
        response = handler()
    except Exception:
        record.delete()
        raise
    record.response_status = response.status_code
    record.response_body = json.loads(json.dumps(response.data, default=str))
    record.save(update_fields=["response_status", "response_body"])
    return response
