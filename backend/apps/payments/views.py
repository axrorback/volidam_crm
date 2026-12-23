from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.audit.services import audit
from apps.common.exceptions import NotFound
from apps.common.permissions import IsAdmin, IsCustomer
from apps.orders.models import Order

from . import services
from .models import Payment
from .serializers import AdminPaymentSerializer, ClickInitializeSerializer, PaymentSerializer, RefundSerializer


class ClickInitializeView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(tags=["payments"], request=ClickInitializeSerializer, responses=None)
    def post(self, request):
        ser = ClickInitializeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        order = Order.objects.filter(id=ser.validated_data["order_id"], customer=request.user).first()
        if order is None:
            raise NotFound("Order not found.")
        return Response(services.start_click_payment(order, request.user))


class PaymentDetailView(APIView):
    @extend_schema(tags=["payments"], responses=PaymentSerializer)
    def get(self, request, payment_id):
        qs = Payment.objects.select_related("order")
        if request.user.role == Role.CUSTOMER:
            qs = qs.filter(order__customer=request.user)
        elif request.user.role == Role.COURIER:
            qs = qs.filter(order__courier=request.user)
        payment = qs.filter(pk=payment_id).first()
        if payment is None:
            raise NotFound("Payment not found.")
        ser_cls = AdminPaymentSerializer if request.user.role in Role.staff_roles() else PaymentSerializer
        return Response(ser_cls(payment).data)


class PaymentRefundView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(tags=["payments"], request=RefundSerializer, responses=PaymentSerializer)
    def post(self, request, payment_id):
        ser = RefundSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        payment = services.request_refund(payment_id, request.user, **ser.validated_data)
        audit(request.user, "payment.refund_requested", payment, request=request, metadata=ser.validated_data)
        return Response(AdminPaymentSerializer(payment).data)
