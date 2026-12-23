from __future__ import annotations

from typing import Any

from apps.common.logging import redact, request_id_var

from .models import AuditLog


def audit(actor, action: str, target=None, *, request=None, metadata: dict[str, Any] | None = None) -> AuditLog:
    target_type = target_id = ""
    if target is not None:
        target_type = target._meta.label_lower
        target_id = str(target.pk)
    return AuditLog.objects.create(
        actor=actor if actor is not None and getattr(actor, "is_authenticated", False) else None,
        actor_role=getattr(actor, "role", "") or "",
        action=action,
        target_type=target_type,
        target_id=target_id,
        metadata=redact(metadata or {}),
        ip_address=request.META.get("REMOTE_ADDR") if request is not None else None,
        request_id=request_id_var.get() or "",
    )
