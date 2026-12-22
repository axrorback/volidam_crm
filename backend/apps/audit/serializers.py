from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", default=None, read_only=True)

    class Meta:
        model = AuditLog
        fields = ["id", "actor", "actor_name", "actor_role", "action", "target_type", "target_id", "metadata", "ip_address", "request_id", "created_at"]
