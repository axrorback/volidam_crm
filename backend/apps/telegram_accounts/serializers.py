from rest_framework import serializers

from apps.accounts.phone import PhoneNumberField

from .models import BotKind


class BotOTPRequestSerializer(serializers.Serializer):
    phone = PhoneNumberField()


class BotOTPVerifySerializer(serializers.Serializer):
    phone = PhoneNumberField()
    code = serializers.RegexField(r"^\d{4,8}$")
    username = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")


class BotRegisterSerializer(serializers.Serializer):
    registration_token = serializers.CharField(max_length=128)
    full_name = serializers.CharField(min_length=2, max_length=150)
    username = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")


class MiniAppLoginSerializer(serializers.Serializer):
    init_data = serializers.CharField(max_length=4096)
    app = serializers.ChoiceField(choices=BotKind.choices, default=BotKind.CUSTOMER)
    device_id = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
