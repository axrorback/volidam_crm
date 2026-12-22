from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle


class OTPRequestThrottle(AnonRateThrottle):
    scope = "otp_request"


class OTPVerifyThrottle(AnonRateThrottle):
    scope = "otp_verify"


class StaffLoginThrottle(AnonRateThrottle):
    scope = "admin_login"


class PhoneScopedThrottle(SimpleRateThrottle):
    """Throttle keyed by the normalized phone number in the request body."""

    scope = "otp_verify"

    def get_cache_key(self, request, view):
        phone = str(request.data.get("phone", ""))[:32]
        if not phone:
            return None
        return self.cache_format % {"scope": self.scope, "ident": phone}
