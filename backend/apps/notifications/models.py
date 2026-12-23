from django.db import models

from apps.common.models import UUIDModel


class Device(UUIDModel):
    class Platform(models.TextChoices):
        IOS = "ios"
        ANDROID = "android"
        WEB = "web"

    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="devices")
    fcm_token = models.CharField(max_length=512, unique=True)
    platform = models.CharField(max_length=8, choices=Platform.choices)
    app = models.CharField(max_length=16, default="customer")
    device_id = models.CharField(max_length=128, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["user", "is_active"])]


class Notification(UUIDModel):
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="notifications")
    type = models.CharField(max_length=48, db_index=True)
    title = models.CharField(max_length=200)
    body = models.CharField(max_length=1000)
    data = models.JSONField(default=dict, blank=True)
    image_url = models.URLField(blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    broadcast = models.ForeignKey("Broadcast", null=True, blank=True, on_delete=models.SET_NULL, related_name="notifications")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at"]), models.Index(fields=["user", "-created_at"])]


class PushLog(models.Model):
    id = models.BigAutoField(primary_key=True)
    device = models.ForeignKey(Device, null=True, on_delete=models.SET_NULL, related_name="+")
    notification = models.ForeignKey(Notification, null=True, on_delete=models.SET_NULL, related_name="push_logs")
    broadcast = models.ForeignKey("Broadcast", null=True, on_delete=models.SET_NULL, related_name="push_logs")
    success = models.BooleanField()
    error = models.CharField(max_length=255, blank=True)
    provider_message_id = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class Broadcast(UUIDModel):
    class Audience(models.TextChoices):
        CUSTOMERS = "CUSTOMERS"
        COURIERS = "COURIERS"
        EVERYONE = "EVERYONE"
        SELECTED = "SELECTED", "Selected users"

    class Status(models.TextChoices):
        DRAFT = "DRAFT"
        SCHEDULED = "SCHEDULED"
        SENDING = "SENDING"
        SENT = "SENT"
        FAILED = "FAILED"
        CANCELLED = "CANCELLED"

    title = models.CharField(max_length=200)
    message = models.CharField(max_length=1000)
    image = models.ImageField(upload_to="broadcasts/", null=True, blank=True)
    deep_link = models.CharField(max_length=300, blank=True)
    audience = models.CharField(max_length=10, choices=Audience.choices)
    selected_users = models.ManyToManyField("accounts.User", blank=True, related_name="+")
    scheduled_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    recipient_count = models.PositiveIntegerField(default=0)
    attempt_count = models.PositiveIntegerField(default=0)
    success_count = models.PositiveIntegerField(default=0)
    failure_count = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
