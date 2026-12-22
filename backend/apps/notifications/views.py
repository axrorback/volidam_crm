from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Device, Notification
from .serializers import DeviceSerializer, NotificationSerializer


@extend_schema(tags=["notifications"])
class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificationSerializer
    filter_backends: list = []

    def get_queryset(self):
        qs = Notification.objects.filter(user=self.request.user)
        if self.request.query_params.get("unread") == "true":
            qs = qs.filter(read_at__isnull=True)
        return qs

    @extend_schema(responses=None)
    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        return Response({"unread": Notification.objects.filter(user=request.user, read_at__isnull=True).count()})

    @extend_schema(request=None, responses=NotificationSerializer)
    @action(detail=True, methods=["patch"])
    def read(self, request, pk=None):
        n = self.get_queryset().filter(pk=pk).first()
        if n is None:
            from apps.common.exceptions import NotFound

            raise NotFound("Notification not found.")
        if n.read_at is None:
            n.read_at = timezone.now()
            n.save(update_fields=["read_at", "updated_at"])
        return Response(NotificationSerializer(n).data)

    @extend_schema(request=None, responses=None)
    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        updated = Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
        return Response({"updated": updated})


class DeviceRegisterView(APIView):
    """Register or refresh an FCM token. A token moves to the current user if
    it was previously registered by someone else on the same phone."""

    @extend_schema(tags=["notifications"], request=DeviceSerializer, responses=DeviceSerializer)
    def post(self, request):
        ser = DeviceSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        with transaction.atomic():
            if d.get("device_id"):
                Device.objects.filter(user=request.user, device_id=d["device_id"]).exclude(fcm_token=d["fcm_token"]).update(is_active=False)
            device, created = Device.objects.update_or_create(
                fcm_token=d["fcm_token"],
                defaults={"user": request.user, "platform": d["platform"], "app": d.get("app", "customer"), "device_id": d.get("device_id", ""), "is_active": True},
            )
        return Response(DeviceSerializer(device).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class DeviceDetailView(APIView):
    @extend_schema(tags=["notifications"], responses=None)
    def delete(self, request, device_id):
        Device.objects.filter(pk=device_id, user=request.user).update(is_active=False)
        return Response(status=status.HTTP_204_NO_CONTENT)
