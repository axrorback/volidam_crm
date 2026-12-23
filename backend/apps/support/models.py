from django.db import models

from apps.common.models import UUIDModel


def _private_storage():
    from django.core.files.storage import storages

    return storages["private"]


class Conversation(UUIDModel):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Waiting for operator"
        ASSIGNED = "ASSIGNED", "Operator assigned"
        RESOLVED = "RESOLVED"
        CLOSED = "CLOSED"

    class Topic(models.TextChoices):
        ORDER = "ORDER", "Order issue"
        PAYMENT = "PAYMENT", "Payment"
        DELIVERY = "DELIVERY", "Delivery"
        ACCOUNT = "ACCOUNT", "Account"
        OTHER = "OTHER", "Other"

    requester = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="support_conversations")
    requester_role = models.CharField(max_length=16)
    subject = models.CharField(max_length=200)
    topic = models.CharField(max_length=10, choices=Topic.choices, default=Topic.OTHER)
    order = models.ForeignKey("orders.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="support_conversations")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    assigned_operator = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_conversations"
    )
    last_message_at = models.DateTimeField(null=True, db_index=True)
    last_message_preview = models.CharField(max_length=200, blank=True)
    requester_unread = models.PositiveIntegerField(default=0)
    operator_unread = models.PositiveIntegerField(default=0)
    first_response_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    rating = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-last_message_at"]
        indexes = [models.Index(fields=["status", "-last_message_at"]), models.Index(fields=["assigned_operator", "status"])]


class Message(models.Model):
    class Kind(models.TextChoices):
        TEXT = "TEXT"
        IMAGE = "IMAGE"
        SYSTEM = "SYSTEM"

    id = models.BigAutoField(primary_key=True)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    sender_role = models.CharField(max_length=16)
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.TEXT)
    body = models.TextField(max_length=4000, blank=True)
    attachment = models.ImageField(upload_to="support/%Y/%m/", storage=_private_storage, null=True, blank=True)
    client_id = models.CharField(max_length=64, blank=True, help_text="Client-generated id for de-duplication")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "sender", "client_id"], condition=~models.Q(client_id=""), name="uniq_support_client_id"
            )
        ]
