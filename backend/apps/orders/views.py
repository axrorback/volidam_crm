from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.cart.serializers import serialize_summary
from apps.common.exceptions import NotFound
from apps.common.idempotency import run_idempotent
from apps.common.permissions import IsCustomer
from apps.ratings.serializers import RateOrderSerializer, RatingSerializer
from apps.ratings.services import rate_order

from . import services
from .models import Order, PaymentMethod
from .selectors import order_detail_qs, tracking_payload
from .serializers import CancelSerializer, CheckoutPreviewSerializer, CheckoutSerializer, OrderDetailSerializer, OrderListSerializer


@extend_schema(tags=["orders"])
class CustomerOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsCustomer]
    filterset_fields = ["status", "payment_method"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return order_detail_qs().filter(customer=self.request.user)

    def get_serializer_class(self):
        return OrderListSerializer if self.action == "list" else OrderDetailSerializer

    @extend_schema(request=CheckoutPreviewSerializer, responses=None)
    @action(detail=False, methods=["post"], url_path="checkout/preview")
    def checkout_preview(self, request):
        ser = CheckoutPreviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        result = services.preview_checkout(request.user, d["address_id"], d.get("current_latitude"), d.get("current_longitude"))
        result["summary"] = serialize_summary(result["summary"], request)
        return Response(result)

    @extend_schema(request=CheckoutSerializer, responses={201: OrderDetailSerializer}, description="Requires an `Idempotency-Key` header.")
    @action(detail=False, methods=["post"])
    def checkout(self, request):
        ser = CheckoutSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data

        def handler():
            order = services.checkout(
                request.user, address_id=d["address_id"], payment_method=d["payment_method"],
                address_confirmed=d["address_confirmed"], notes=d["notes"],
                current_latitude=d.get("current_latitude"), current_longitude=d.get("current_longitude"),
            )
            data = OrderDetailSerializer(order_detail_qs().get(pk=order.pk), context={"request": request}).data
            if order.payment_method == PaymentMethod.CLICK:
                from apps.payments.services import start_click_payment

                try:
                    data["click"] = start_click_payment(order, request.user)
                except Exception as exc:  # order exists; app can retry /payments/click/initialize/
                    data["click"] = {"error": getattr(exc, "code", "CLICK_UNAVAILABLE")}
            return Response(data, status=status.HTTP_201_CREATED)

        return run_idempotent(request, "checkout", handler)

    @extend_schema(request=CancelSerializer, responses=OrderDetailSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        ser = CancelSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        self.get_object()
        services.cancel_order(pk, request.user, ser.validated_data["reason"])
        return Response(OrderDetailSerializer(order_detail_qs().get(pk=pk)).data)

    @extend_schema(request=RateOrderSerializer, responses=RatingSerializer)
    @action(detail=True, methods=["post"])
    def rating(self, request, pk=None):
        ser = RateOrderSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        return Response(RatingSerializer(rate_order(pk, request.user, **ser.validated_data)).data)


class OrderTrackingViewSet(viewsets.ViewSet):
    """GET /orders/{id}/tracking/ for the order owner or staff."""

    @extend_schema(tags=["orders"], responses=None)
    def retrieve(self, request, pk=None):
        qs = order_detail_qs()
        if request.user.role == Role.CUSTOMER:
            qs = qs.filter(customer=request.user)
        elif request.user.role not in Role.staff_roles():
            qs = Order.objects.none()
        order = qs.filter(pk=pk).first()
        if order is None:
            raise NotFound("Order not found.")
        return Response(tracking_payload(order))
