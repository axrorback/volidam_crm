from __future__ import annotations

import logging

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from drf_spectacular.utils import extend_schema
from rest_framework import permissions
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.audit.services import audit
from apps.common.exceptions import NotFound
from apps.common.permissions import IsAdmin, IsCustomer
from apps.common.renderers import RawJSONRenderer
from apps.orders.models import Order

from . import services
from .models import Payment
from .serializers import AdminPaymentSerializer, ClickInitializeSerializer, PaymentSerializer, RefundSerializer

logger = logging.getLogger(__name__)


class ClickInitializeView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(tags=["payments"], request=ClickInitializeSerializer, responses=None)
    def post(self, request):
        ser = ClickInitializeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        order = Order.objects.filter(id=ser.validated_data["order_id"], customer=request.user).first()
        if order is None:
            raise NotFound("Order not found.")
        return Response(services.click_payment_link(order, request.user))


@method_decorator(csrf_exempt, name="dispatch")
class _ClickCallbackView(APIView):
    """Server-to-server Click callbacks. Authenticated by the md5 sign_string."""

    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []
    throttle_classes: list = []
    renderer_classes = [RawJSONRenderer]
    parser_classes = [FormParser, MultiPartParser, JSONParser]
    handler = None

    def post(self, request):
        params = {k: (v[0] if isinstance(v, list) else v) for k, v in request.data.items()}
        result = type(self).handler(params)
        logger.info("Click callback", extra={"merchant_trans_id": params.get("merchant_trans_id"), "error": result.get("error")})
        return Response(result)


@extend_schema(tags=["payments"], request=None, responses=None, description="Click SHOP-API Prepare (action=0) callback.")
class ClickPrepareView(_ClickCallbackView):
    handler = staticmethod(services.click_prepare)


@extend_schema(tags=["payments"], request=None, responses=None, description="Click SHOP-API Complete (action=1) callback.")
class ClickCompleteView(_ClickCallbackView):
    handler = staticmethod(services.click_complete)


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
