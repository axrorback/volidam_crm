from __future__ import annotations

import contextvars
import logging
import re

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)
user_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("user_id", default=None)

SENSITIVE_KEYS = re.compile(
    r"(otp|code|password|token|secret|sign_string|authorization|refresh|access)", re.IGNORECASE
)
_KV_PATTERN = re.compile(
    r"(?P<key>\b(?:otp|code|password|token|secret|sign_string|refresh|access)\b\s*[=:]\s*)(?P<val>[^\s,&;]+)",
    re.IGNORECASE,
)
_PHONE_PATTERN = re.compile(r"\+?998\d{5}(\d{4})")


def mask_phone(phone: str | None) -> str:
    if not phone:
        return ""
    return phone[:4] + "*****" + phone[-4:] if len(phone) > 8 else "****"


def redact(value):
    if isinstance(value, dict):
        return {k: ("[REDACTED]" if SENSITIVE_KEYS.search(str(k)) else redact(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        value = _KV_PATTERN.sub(lambda m: m.group("key") + "[REDACTED]", value)
        return _PHONE_PATTERN.sub(lambda m: "+998*****" + m.group(1), value)
    return value


class RequestContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        record.user_id = user_id_var.get()
        record.service = "volidam-backend"
        return True


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = redact(record.args)
            else:
                record.args = tuple(redact(a) for a in record.args)
        return True
