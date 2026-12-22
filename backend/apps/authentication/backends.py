from django.contrib.auth.backends import ModelBackend

from apps.accounts.phone import InvalidPhoneNumber, normalize_phone


class PhoneBackend(ModelBackend):
    def authenticate(self, request, phone=None, password=None, **kwargs):
        phone = phone or kwargs.get("username")
        if not phone:
            return None
        try:
            phone = normalize_phone(phone)
        except InvalidPhoneNumber:
            return None
        return super().authenticate(request, username=phone, password=password)
