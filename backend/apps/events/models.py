import uuid

from django.db import models


class OutboxEvent(models.Model):
    """Transactional outbox row. Written in the same DB transaction as the
    business change; published to Kafka only after commit by a relay task."""

    class Status(models.TextChoices):
        PENDING = "PENDING"
        PUBLISHED = "PUBLISHED"
        FAILED = "FAILED"
        DEAD = "DEAD"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)  # event_id
    event_type = models.CharField(max_length=64, db_index=True)
    topic = models.CharField(max_length=128)
    aggregate_type = models.CharField(max_length=64)
    aggregate_id = models.CharField(max_length=64, db_index=True)
    schema_version = models.PositiveSmallIntegerField(default=1)
    payload = models.JSONField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    retry_count = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["status", "created_at"])]
        ordering = ["created_at"]

    def envelope(self) -> dict:
        return {
            "event_id": str(self.id),
            "event_type": self.event_type,
            "schema_version": self.schema_version,
            "aggregate_type": self.aggregate_type,
            "aggregate_id": self.aggregate_id,
            "occurred_at": self.created_at.isoformat(),
            "payload": self.payload,
        }


class ProcessedEvent(models.Model):
    """Consumer-side idempotency: one row per (consumer group, event)."""

    id = models.BigAutoField(primary_key=True)
    consumer = models.CharField(max_length=64)
    event_id = models.UUIDField()
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["consumer", "event_id"], name="uniq_processed_event")]


class DeadLetterEvent(models.Model):
    id = models.BigAutoField(primary_key=True)
    consumer = models.CharField(max_length=64)
    event_id = models.UUIDField(null=True)
    event_type = models.CharField(max_length=64, blank=True)
    envelope = models.JSONField()
    error = models.TextField()
    resolved_at = models.DateTimeField(null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
