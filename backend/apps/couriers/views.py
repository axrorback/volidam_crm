from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsCourier
from apps.delivery import services as delivery
from apps.delivery.serializers import CompleteDeliverySerializer, DeliveryProofSerializer, FailureSerializer
from apps.dispatch import services as dispatch
from apps.dispatch.models import DispatchOffer
from apps.dispatch.services import offer_payload
from apps.orders.models import Order, OrderStatus
from apps.payments.services import confirm_cash_collection

from . import services
from .models import CourierProfile, CourierShift
from .selectors import active_order_count, capacity_for, courier_statistics
from .serializers import (
    CashCollectedSerializer,
    CourierOrderSerializer,
    CourierProfileSerializer,
    LocationUpdateSerializer,
    RejectOfferSerializer,
    ReleaseSerializer,
    ShiftSerializer,
)

S = OrderStatus
COURIER_CONTACT_STATUSES = (S.ACCEPTED, S.PICKED_UP, S.ON_THE_WAY, S.FAILED_DELIVERY)
STATUS_GROUPS = {
    "active": [S.ASSIGNED, S.ACCEPTED, S.PICKED_UP, S.ON_THE_WAY],
    "completed": [S.DELIVERED],
    "failed": [S.FAILED_DELIVERY, S.RETURNED],
}


def _profile(request) -> CourierProfile:
    return CourierProfile.objects.select_related("user").get(user=request.user)


def _profile_response(request):
    profile = _profile(request)
    data = CourierProfileSerializer(profile).data
    capacity, max_orders = capacity_for(profile)
    active = active_order_count(request.user.pk)
    data.update({"active_orders": active, "capacity_liters": capacity, "max_active_orders_effective": max_orders, "can_accept_orders": profile.is_online and active < max_orders})
    return data


class CourierProfileView(APIView):
    permission_classes = [IsCourier]

    @extend_schema(tags=["courier"], responses=CourierProfileSerializer)
    def get(self, request):
        return Response(_profile_response(request))


class CourierOnlineView(APIView):
    permission_classes = [IsCourier]

    @extend_schema(tags=["courier"], request=None, responses=CourierProfileSerializer)
    def post(self, request):
        services.go_online(request.user)
        return Response(_profile_response(request))


class CourierOfflineView(APIView):
    permission_classes = [IsCourier]

    @extend_schema(tags=["courier"], request=None, responses=CourierProfileSerializer)
    def post(self, request):
        services.go_offline(request.user)
        return Response(_profile_response(request))


class CourierShiftView(APIView):
    permission_classes = [IsCourier]

    @extend_schema(tags=["courier"], responses=None)
    def get(self, request):
        profile = _profile(request)
        current = CourierShift.objects.filter(courier=profile, ended_at__isnull=True).first()
        history = CourierShift.objects.filter(courier=profile)[:30]
        return Response({
            "current": ShiftSerializer(current).data if current else None,
            "history": ShiftSerializer(history, many=True).data,
        })


class CourierStatisticsView(APIView):
    permission_classes = [IsCourier]

    @extend_schema(tags=["courier"], responses=None, parameters=[OpenApiParameter("date_from", str), OpenApiParameter("date_to", str)])
    def get(self, request):
        df = parse_date(request.query_params.get("date_from", "") or "")
        dt = parse_date(request.query_params.get("date_to", "") or "")
        return Response(courier_statistics(_profile(request), df, dt))


class CourierLocationView(APIView):
    """REST fallback for location updates (the WebSocket is preferred)."""

    permission_classes = [IsCourier]

    @extend_schema(tags=["courier"], request=LocationUpdateSerializer, responses=None)
    def post(self, request):
        ser = LocationUpdateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return Response(services.record_location(request.user, **ser.validated_data))


@extend_schema(tags=["courier"])
class CourierOfferViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsCourier]
    pagination_class = None
    filter_backends: list = []

    def get_queryset(self):
        from django.utils import timezone

        return DispatchOffer.objects.filter(courier=self.request.user, status=DispatchOffer.Status.PENDING, expires_at__gt=timezone.now())

    @extend_schema(responses=None)
    def list(self, request):
        return Response([offer_payload(o) for o in self.get_queryset()])

    @extend_schema(request=None, responses=None)
    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        orders = dispatch.accept_offer(pk, request.user)
        return Response({"orders": CourierOrderSerializer(orders, many=True).data, "_message": "Offer accepted."})

    @extend_schema(request=RejectOfferSerializer, responses=None)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        ser = RejectOfferSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        dispatch.reject_offer(pk, request.user, ser.validated_data["reason"])
        return Response({"_message": "Offer rejected."})


@extend_schema(tags=["courier"])
class CourierOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsCourier]
    serializer_class = CourierOrderSerializer
    filter_backends: list = []

    def get_queryset(self):
        qs = Order.objects.filter(courier=self.request.user).select_related("customer", "warehouse").prefetch_related("items", "payments", "delivery_proofs").order_by("-created_at")
        group = self.request.query_params.get("group")
        if group in STATUS_GROUPS:
            qs = qs.filter(status__in=STATUS_GROUPS[group])
        return qs

    def _detail(self, pk):
        return Response(CourierOrderSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(request=None)
    @action(detail=True, methods=["post"], url_path="accept")
    def accept_assignment(self, request, pk=None):
        offer = DispatchOffer.objects.filter(courier=request.user, kind=DispatchOffer.Kind.ASSIGNMENT, status=DispatchOffer.Status.PENDING, offer_orders__order_id=pk).first()
        if offer is None:
            from apps.common.exceptions import Conflict

            raise Conflict("No pending assignment for this order.", "NO_PENDING_ASSIGNMENT")
        dispatch.accept_offer(offer.id, request.user)
        return self._detail(pk)

    @extend_schema(request=RejectOfferSerializer)
    @action(detail=True, methods=["post"], url_path="reject")
    def reject_assignment(self, request, pk=None):
        ser = RejectOfferSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        offer = DispatchOffer.objects.filter(courier=request.user, kind=DispatchOffer.Kind.ASSIGNMENT, status=DispatchOffer.Status.PENDING, offer_orders__order_id=pk).first()
        if offer is None:
            from apps.common.exceptions import Conflict

            raise Conflict("No pending assignment for this order.", "NO_PENDING_ASSIGNMENT")
        dispatch.reject_offer(offer.id, request.user, ser.validated_data["reason"])
        return Response({"_message": "Assignment rejected."})

    @extend_schema(request=None)
    @action(detail=True, methods=["post"])
    def pickup(self, request, pk=None):
        delivery.confirm_pickup(pk, request.user)
        return self._detail(pk)

    @extend_schema(request=None)
    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        delivery.start_delivery(pk, request.user)
        return self._detail(pk)

    @extend_schema(request=CashCollectedSerializer)
    @action(detail=True, methods=["post"], url_path="cash-collected")
    def cash_collected(self, request, pk=None):
        ser = CashCollectedSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        confirm_cash_collection(pk, request.user, ser.validated_data["amount"])
        return self._detail(pk)

    @extend_schema(request=CompleteDeliverySerializer, responses=DeliveryProofSerializer)
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        ser = CompleteDeliverySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        proof = delivery.complete_delivery(pk, request.user, **ser.validated_data)
        order = self.get_queryset().get(pk=pk)
        return Response(
            {"order": CourierOrderSerializer(order).data, "verification": {"result": proof.result, "distance_m": proof.distance_m, "review_status": proof.review_status}},
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=FailureSerializer)
    @action(detail=True, methods=["post"])
    def fail(self, request, pk=None):
        ser = FailureSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        delivery.report_failure(pk, request.user, ser.validated_data["reason"], ser.validated_data["note"])
        return self._detail(pk)

    @extend_schema(request=ReleaseSerializer)
    @action(detail=True, methods=["post"])
    def release(self, request, pk=None):
        ser = ReleaseSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        dispatch.courier_release_order(pk, request.user, ser.validated_data["reason"])
        return Response({"_message": "Order released."})


class CourierBannerView(ListAPIView):
    permission_classes = [IsCourier]
    pagination_class = None
    filter_backends: list = []

    def get_serializer_class(self):
        from apps.advertisements.serializers import BannerSerializer

        return BannerSerializer

    def get_queryset(self):
        from apps.advertisements.selectors import active_banners_for

        return active_banners_for(self.request.user, "courier")
