from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.permissions import IsCustomer

from . import services
from .geocoding import get_geocoder
from .models import Address
from .serializers import AddressSerializer, ReverseGeocodeQuerySerializer


@extend_schema(tags=["addresses"])
class AddressViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet,
):
    serializer_class = AddressSerializer
    permission_classes = [IsCustomer]
    pagination_class = None
    filter_backends: list = []

    def get_queryset(self):
        return Address.objects.filter(customer=self.request.user, is_deleted=False)

    def perform_create(self, serializer):
        serializer.instance = services.create_address(self.request.user, serializer.validated_data)

    def perform_update(self, serializer):
        serializer.instance = services.update_address(serializer.instance, serializer.validated_data)

    def perform_destroy(self, instance):
        services.delete_address(instance)

    @action(detail=True, methods=["post"], url_path="set-default")
    def set_default(self, request, pk=None):
        address = services.update_address(self.get_object(), {"is_default": True})
        return Response(AddressSerializer(address).data)

    @extend_schema(parameters=[ReverseGeocodeQuerySerializer])
    @action(detail=False, methods=["get"], url_path="reverse-geocode")
    def reverse_geocode(self, request):
        q = ReverseGeocodeQuerySerializer(data=request.query_params)
        q.is_valid(raise_exception=True)
        result = get_geocoder().reverse(q.validated_data["latitude"], q.validated_data["longitude"])
        return Response({"found": result is not None, "address": result})
