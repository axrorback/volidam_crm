from __future__ import annotations

import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


class ServiceError(Exception):
    """Business rule violation raised from the service layer."""

    status_code = status.HTTP_400_BAD_REQUEST
    code = "BUSINESS_RULE_VIOLATION"
    message = "The operation is not allowed."

    def __init__(self, message: str | None = None, code: str | None = None, *, status_code: int | None = None, details=None):
        self.message = message or self.message
        self.code = code or self.code
        if status_code is not None:
            self.status_code = status_code
        self.details = details
        super().__init__(self.message)


class NotFound(ServiceError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "NOT_FOUND"
    message = "Resource not found."


class Conflict(ServiceError):
    status_code = status.HTTP_409_CONFLICT
    code = "CONFLICT"
    message = "The resource state does not allow this operation."


class Forbidden(ServiceError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "FORBIDDEN"
    message = "You do not have permission to perform this action."


_DRF_CODES = {
    exceptions.NotAuthenticated: "NOT_AUTHENTICATED",
    exceptions.AuthenticationFailed: "AUTHENTICATION_FAILED",
    exceptions.PermissionDenied: "FORBIDDEN",
    exceptions.NotFound: "NOT_FOUND",
    exceptions.MethodNotAllowed: "METHOD_NOT_ALLOWED",
    exceptions.Throttled: "RATE_LIMITED",
    exceptions.ValidationError: "VALIDATION_ERROR",
    exceptions.ParseError: "PARSE_ERROR",
    exceptions.UnsupportedMediaType: "UNSUPPORTED_MEDIA_TYPE",
}


def _error(code: str, message: str, http_status: int, details=None, headers=None) -> Response:
    body = {"success": False, "error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return Response(body, status=http_status, headers=headers)


def envelope_exception_handler(exc, context):
    if isinstance(exc, ServiceError):
        return _error(exc.code, exc.message, exc.status_code, exc.details)
    if isinstance(exc, DjangoValidationError):
        exc = exceptions.ValidationError(getattr(exc, "message_dict", None) or exc.messages)
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    if isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    response = exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled API exception", exc_info=exc)
        return _error("INTERNAL_ERROR", "An unexpected error occurred.", status.HTTP_500_INTERNAL_SERVER_ERROR)

    code = "ERROR"
    for cls, value in _DRF_CODES.items():
        if isinstance(exc, cls):
            code = value
            break
    if isinstance(exc, exceptions.AuthenticationFailed) and isinstance(exc.detail, dict):
        code = str(exc.detail.get("code", code)).upper()

    if isinstance(exc, exceptions.ValidationError):
        message = "Validation failed."
        details = response.data
    else:
        detail = getattr(exc, "detail", None)
        if isinstance(detail, dict):
            message = str(detail.get("detail", detail.get("message", "Request failed.")))
        else:
            message = str(detail) if detail else "Request failed."
        details = None
    headers = {k: v for k, v in response.items()}
    return _error(code, message, response.status_code, details, headers=headers)
