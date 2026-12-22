from __future__ import annotations

from rest_framework.renderers import JSONRenderer


class EnvelopeJSONRenderer(JSONRenderer):
    """Wrap every successful JSON response in ``{success, data, message}``.

    Error responses are already shaped by ``envelope_exception_handler``.
    """

    def render(self, data, accepted_media_type=None, renderer_context=None):
        response = (renderer_context or {}).get("response")
        if response is not None and getattr(response, "skip_envelope", False):
            return super().render(data, accepted_media_type, renderer_context)
        if isinstance(data, dict) and data.get("success") in (True, False) and ("data" in data or "error" in data):
            return super().render(data, accepted_media_type, renderer_context)
        status_code = getattr(response, "status_code", 200)
        if status_code == 204:
            return b""
        if status_code >= 400:
            payload = {"success": False, "error": {"code": "ERROR", "message": "Request failed", "details": data}}
        else:
            message = "Success"
            if isinstance(data, dict) and "_message" in data:
                data = dict(data)
                message = data.pop("_message")
            payload = {"success": True, "data": data, "message": message}
        return super().render(payload, accepted_media_type, renderer_context)


class RawJSONRenderer(JSONRenderer):
    """Plain JSON renderer used by third-party callbacks (Click)."""
