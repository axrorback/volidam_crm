from django.db.models import Count, Q
from django.http import FileResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.common.exceptions import NotFound
from apps.common.permissions import IsCustomerOrCourier, IsOperator

from . import services
from .models import Conversation, Message
from .serializers import AssignSerializer, PostMessageSerializer, RateSerializer, StartConversationSerializer, StatusSerializer


def _messages_response(request, conv):
    qs = conv.messages.select_related("sender")
    before = request.query_params.get("before")
    if before and before.isdigit():
        qs = qs.filter(id__lt=int(before))
    msgs = list(qs.order_by("-id")[:50])[::-1]
    services.mark_read(conv, request.user)
    return Response({"conversation": services.conversation_summary(conv), "messages": [services.message_payload(m) for m in msgs], "has_more": len(msgs) == 50})


@extend_schema(tags=["support"])
class ConversationViewSet(viewsets.ViewSet):
    """Customer/courier side of the support chat."""

    permission_classes = [IsCustomerOrCourier]

    @extend_schema(responses=None)
    def list(self, request):
        convs = Conversation.objects.filter(requester=request.user).select_related("requester", "assigned_operator", "order")[:50]
        return Response([services.conversation_summary(c) for c in convs])

    @extend_schema(request=StartConversationSerializer, responses=None)
    def create(self, request):
        ser = StartConversationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        conv = services.start_conversation(request.user, subject=d["subject"], body=d["message"], topic=d["topic"], order_id=d.get("order_id"))
        return Response(services.conversation_summary(conv), status=status.HTTP_201_CREATED)

    @extend_schema(responses=None)
    def retrieve(self, request, pk=None):
        return _messages_response(request, services.get_conversation_for(request.user, pk))

    @extend_schema(request=PostMessageSerializer, responses=None)
    @action(detail=True, methods=["post"])
    def messages(self, request, pk=None):
        conv = services.get_conversation_for(request.user, pk)
        ser = PostMessageSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        msg = services.post_message(conv, request.user, **ser.validated_data)
        return Response(services.message_payload(msg), status=status.HTTP_201_CREATED)

    @extend_schema(request=RateSerializer, responses=None)
    @action(detail=True, methods=["post"])
    def rate(self, request, pk=None):
        ser = RateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        conv = services.rate(services.get_conversation_for(request.user, pk), request.user, ser.validated_data["rating"])
        return Response(services.conversation_summary(conv))


@extend_schema(tags=["support-operator"])
class OperatorConversationViewSet(viewsets.ViewSet):
    """Operator dashboard API (OPERATOR, ADMIN, SUPERADMIN)."""

    permission_classes = [IsOperator]

    @extend_schema(responses=None)
    def list(self, request):
        qs = Conversation.objects.select_related("requester", "assigned_operator", "order")
        st = request.query_params.get("status")
        if st:
            qs = qs.filter(status__in=st.split(","))
        scope = request.query_params.get("scope")
        if scope == "mine":
            qs = qs.filter(assigned_operator=request.user)
        elif scope == "unassigned":
            qs = qs.filter(assigned_operator__isnull=True)
        q = request.query_params.get("q")
        if q:
            qs = qs.filter(Q(subject__icontains=q) | Q(requester__phone__icontains=q) | Q(requester__full_name__icontains=q) | Q(order__order_number__icontains=q))
        role = request.query_params.get("requester_role")
        if role:
            qs = qs.filter(requester_role=role)
        return Response([services.conversation_summary(c) for c in qs[:200]])

    @extend_schema(responses=None)
    @action(detail=False, methods=["get"])
    def stats(self, request):
        agg = Conversation.objects.aggregate(
            open=Count("id", filter=Q(status="OPEN")),
            assigned=Count("id", filter=Q(status="ASSIGNED")),
            mine=Count("id", filter=Q(status="ASSIGNED", assigned_operator=request.user)),
            resolved=Count("id", filter=Q(status__in=["RESOLVED", "CLOSED"])),
        )
        operators = User.objects.filter(role__in=Role.staff_roles(), is_active=True).values("id", "full_name", "role")
        return Response({**agg, "operators": list(operators)})

    @extend_schema(responses=None)
    def retrieve(self, request, pk=None):
        conv = services.get_conversation_for(request.user, pk)
        resp = _messages_response(request, conv)
        resp.data["context"] = _requester_context(conv)
        return resp

    @extend_schema(request=PostMessageSerializer, responses=None)
    @action(detail=True, methods=["post"])
    def messages(self, request, pk=None):
        conv = services.get_conversation_for(request.user, pk)
        ser = PostMessageSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        msg = services.post_message(conv, request.user, **ser.validated_data)
        return Response(services.message_payload(msg), status=status.HTTP_201_CREATED)

    @extend_schema(request=AssignSerializer, responses=None)
    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        ser = AssignSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        target = None
        if ser.validated_data.get("operator_id"):
            target = User.objects.filter(pk=ser.validated_data["operator_id"], role__in=Role.staff_roles()).first()
            if target is None:
                raise NotFound("Operator not found.")
        conv = services.assign(pk, request.user, target)
        return Response(services.conversation_summary(services.get_conversation_for(request.user, conv.pk)))

    @extend_schema(request=StatusSerializer, responses=None)
    @action(detail=True, methods=["post"], url_path="status")
    def set_status(self, request, pk=None):
        ser = StatusSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        conv = services.set_status(pk, request.user, ser.validated_data["status"])
        return Response(services.conversation_summary(services.get_conversation_for(request.user, conv.pk)))


def _requester_context(conv: Conversation) -> dict:
    """Side panel data: who is writing and their recent orders."""
    from apps.orders.models import Order

    user = conv.requester
    field = "customer" if user.role == Role.CUSTOMER else "courier"
    orders = Order.objects.filter(**{field: user}).order_by("-created_at")[:5]
    return {
        "user": {"id": str(user.id), "full_name": user.full_name, "phone": user.phone, "role": user.role, "date_joined": user.date_joined.isoformat(), "is_active": user.is_active},
        "recent_orders": [
            {"id": str(o.id), "order_number": o.order_number, "status": o.status, "total_amount": str(o.total_amount), "payment_method": o.payment_method, "payment_status": o.payment_status, "created_at": o.created_at.isoformat()}
            for o in orders
        ],
    }


class MessageAttachmentView(APIView):
    """Streams a private chat attachment to a participant."""

    @extend_schema(tags=["support"], responses=None)
    def get(self, request, message_id):
        msg = Message.objects.select_related("conversation").filter(pk=message_id).first()
        if msg is None or not msg.attachment:
            raise NotFound()
        services.get_conversation_for(request.user, msg.conversation_id)
        return FileResponse(msg.attachment.open("rb"), content_type="image/jpeg")
