from rest_framework import serializers

from apps.common.validators import validate_image_upload

from .models import Conversation


class StartConversationSerializer(serializers.Serializer):
    subject = serializers.CharField(max_length=200)
    topic = serializers.ChoiceField(choices=Conversation.Topic.choices, default=Conversation.Topic.OTHER)
    message = serializers.CharField(max_length=4000)
    order_id = serializers.UUIDField(required=False, allow_null=True)


class PostMessageSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=4000, required=False, allow_blank=True, default="")
    attachment = serializers.ImageField(required=False, allow_null=True)
    client_id = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")

    def validate_attachment(self, value):
        if value:
            validate_image_upload(value)
        return value


class AssignSerializer(serializers.Serializer):
    operator_id = serializers.UUIDField(required=False, allow_null=True)


class StatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["OPEN", "RESOLVED", "CLOSED"])


class RateSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
