from __future__ import annotations

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from django.http import FileResponse
from django.utils.text import slugify
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.advertisements.models import Advertisement
from apps.advertisements.serializers import AdminAdvertisementSerializer
from apps.analytics import services as analytics
from apps.analytics.export import export_rows
from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.audit.services import audit
from apps.authentication.services import revoke_sessions
from apps.catalog.models import Category, Product, ProductImage
from apps.catalog.selectors import products_with_availability
from apps.catalog.serializers import AdminCategorySerializer, AdminProductSerializer, ProductImageUploadSerializer
from apps.common.exceptions import Conflict, Forbidden, NotFound
from apps.common.models import SystemSettings
from apps.common.permissions import IsAdmin, IsOperator
from apps.couriers import services as courier_services
from apps.couriers.models import CourierLocation, CourierProfile, CourierShift
from apps.couriers.selectors import courier_statistics
from apps.couriers.serializers import CourierCreateSerializer, CourierProfileSerializer, CourierUpdateSerializer, ShiftSerializer
from apps.delivery.models import DeliveryProof
from apps.delivery.serializers import DeliveryProofSerializer, ReviewSerializer
from apps.delivery.services import review_proof
from apps.dispatch.services import admin_assign
from apps.inventory import services as inventory
from apps.inventory.models import Stock, StockMovement, Warehouse
from apps.inventory.serializers import StockMovementSerializer, StockOperationSerializer, StockSerializer, WarehouseSerializer
from apps.notifications.models import Broadcast
from apps.notifications.serializers import BroadcastSerializer
from apps.notifications.services import notify_user
from apps.orders import services as order_services
from apps.orders.models import Order, OrderStatus
from apps.orders.serializers import CancelSerializer
from apps.payments.balance import adjust_balance, balance_annotation, balance_summary
from apps.payments.models import BalanceEntry, Payment
from apps.payments.serializers import AdminPaymentSerializer, BalanceAdjustmentSerializer, BalanceEntrySerializer
from apps.ratings.models import Rating
from apps.ratings.serializers import AdminRatingSerializer

from .selectors import live_map_snapshot
from .serializers import (
    AdminCustomerDetailSerializer,
    AdminCustomerSerializer,
    AdminOrderDetailSerializer,
    AdminOrderListSerializer,
    AssignSerializer,
    OperatorCreateSerializer,
    OperatorSerializer,
    StatusActionSerializer,
    SystemSettingsSerializer,
)


class AdminViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAdmin]


# --------------------------------------------------------------------- customers
@extend_schema(tags=["admin-customers"])
class CustomerAdminViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, AdminViewSet):
    """Operators can look customers up (support); only admins can suspend."""

    permission_classes = [IsOperator]
    search_fields = ["phone", "full_name"]
    filterset_fields = ["is_active"]
    ordering_fields = ["date_joined", "order_count", "total_spent", "balance"]
    ordering = ["-date_joined"]

    def get_queryset(self):
        qs = User.objects.filter(role=Role.CUSTOMER).annotate(
            balance=balance_annotation(),
            order_count=Count("orders", distinct=True),
            total_spent=Coalesce(Sum("orders__total_amount", filter=Q(orders__status=OrderStatus.DELIVERED)), 0, output_field=__import__("django.db.models", fromlist=["DecimalField"]).DecimalField()),
        )
        side = self.request.query_params.get("balance")
        if side == "debt":
            return qs.filter(balance__lt=0)
        return qs.filter(balance__gt=0) if side == "credit" else qs

    def get_serializer_class(self):
        return AdminCustomerDetailSerializer if self.action == "retrieve" else AdminCustomerSerializer

    @action(detail=True, methods=["get"])
    def orders(self, request, pk=None):
        page = self.paginate_queryset(Order.objects.filter(customer_id=pk).select_related("customer", "courier"))
        return self.get_paginated_response(AdminOrderListSerializer(page, many=True).data)

    @extend_schema(responses=None)
    @action(detail=False, methods=["get"], url_path="balance-summary")
    def balance_summary(self, request):
        return Response(balance_summary())

    @extend_schema(responses=BalanceEntrySerializer(many=True))
    @action(detail=True, methods=["get"], url_path="balance-entries")
    def balance_entries(self, request, pk=None):
        page = self.paginate_queryset(BalanceEntry.objects.filter(customer_id=pk).select_related("order", "actor"))
        return self.get_paginated_response(BalanceEntrySerializer(page, many=True).data)

    @extend_schema(request=BalanceAdjustmentSerializer, responses=BalanceEntrySerializer)
    @balance_entries.mapping.post
    def adjust(self, request, pk=None):
        """Record money that changed hands outside an order, such as a debt paid by card."""
        if request.user.role not in Role.admin_roles():
            raise Forbidden("Administrator access required.")
        ser = BalanceAdjustmentSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        customer = self.get_object()
        with transaction.atomic():
            entry = adjust_balance(customer, actor=request.user, **ser.validated_data)
            audit(request.user, "customer.balance_adjusted", customer, request=request, metadata={"amount": str(entry.amount), "comment": entry.comment})
            verb = "qabul qilindi" if entry.amount > 0 else "qaytarildi"
            notify_user(customer.pk, "Hisobingiz yangilandi", f"{abs(entry.amount):.0f} so'm {verb}. Hozirgi holatni profilingizda ko'rasiz.", type_="balance.adjusted")
        return Response(BalanceEntrySerializer(entry).data, status=status.HTTP_201_CREATED)

    def _set_active(self, request, pk, active: bool):
        if request.user.role not in Role.admin_roles():
            raise NotFound()
        user = self.get_queryset().get(pk=pk)
        user.is_active = active
        user.save(update_fields=["is_active"])
        if not active:
            revoke_sessions(user, reason="suspended")
        audit(request.user, "customer.suspended" if not active else "customer.reactivated", user, request=request)
        return Response(AdminCustomerSerializer(self.get_queryset().get(pk=pk)).data)

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        return self._set_active(request, pk, False)

    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        return self._set_active(request, pk, True)


# ---------------------------------------------------------------------- couriers
@extend_schema(tags=["admin-couriers"])
class CourierAdminViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, AdminViewSet):
    serializer_class = CourierProfileSerializer
    search_fields = ["user__phone", "user__full_name"]
    filterset_fields = ["is_online", "is_authorized"]
    ordering = ["-is_online", "user__full_name"]
    lookup_field = "user_id"

    def get_queryset(self):
        return CourierProfile.objects.select_related("user").annotate(
            active_orders=Count("user__courier_orders", filter=Q(user__courier_orders__status__in=["ASSIGNED", "ACCEPTED", "PICKED_UP", "ON_THE_WAY"]))
        )

    def get_serializer_class(self):
        if self.action in ("update", "partial_update"):
            return CourierUpdateSerializer
        return CourierProfileSerializer

    def update(self, request, *args, **kwargs):
        super().update(request, *args, **kwargs)
        return Response(CourierProfileSerializer(self.get_object()).data)

    @extend_schema(request=CourierCreateSerializer, responses=CourierProfileSerializer)
    def create(self, request):
        ser = CourierCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        profile = courier_services.create_courier(created_by=request.user, **ser.validated_data)
        audit(request.user, "courier.created", profile.user, request=request, metadata={"phone_suffix": profile.user.phone[-4:]})
        return Response(CourierProfileSerializer(profile).data, status=status.HTTP_201_CREATED)

    def _authorize(self, request, authorized: bool):
        profile = self.get_object()
        courier_services.set_authorization(profile, authorized, request.user)
        audit(request.user, "courier.authorized" if authorized else "courier.revoked", profile.user, request=request)
        return Response(CourierProfileSerializer(self.get_object()).data)

    @action(detail=True, methods=["post"])
    def authorize(self, request, user_id=None):
        return self._authorize(request, True)

    @action(detail=True, methods=["post"])
    def revoke(self, request, user_id=None):
        return self._authorize(request, False)

    @action(detail=True, methods=["post"])
    def activate(self, request, user_id=None):
        profile = self.get_object()
        User.objects.filter(pk=profile.user_id).update(is_active=True)
        audit(request.user, "courier.activated", profile.user, request=request)
        return Response(CourierProfileSerializer(self.get_object()).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, user_id=None):
        profile = self.get_object()
        if profile.is_online:
            courier_services.go_offline(profile.user, reason="deactivated")
        User.objects.filter(pk=profile.user_id).update(is_active=False)
        revoke_sessions(profile.user, reason="deactivated")
        audit(request.user, "courier.deactivated", profile.user, request=request)
        return Response(CourierProfileSerializer(self.get_object()).data)

    @action(detail=True, methods=["get"])
    def shifts(self, request, user_id=None):
        page = self.paginate_queryset(CourierShift.objects.filter(courier=self.get_object()))
        return self.get_paginated_response(ShiftSerializer(page, many=True).data)

    @action(detail=True, methods=["get"])
    def statistics(self, request, user_id=None):
        r = analytics.parse_range(request.query_params)
        return Response(courier_statistics(self.get_object(), r.start, r.end))

    @action(detail=True, methods=["get"])
    def deliveries(self, request, user_id=None):
        qs = Order.objects.filter(courier_id=user_id).select_related("customer", "courier")
        group = request.query_params.get("group")
        if group == "delivered":
            qs = qs.filter(status=OrderStatus.DELIVERED)
        elif group == "failed":
            qs = qs.filter(status__in=[OrderStatus.FAILED_DELIVERY, OrderStatus.RETURNED])
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(AdminOrderListSerializer(page, many=True).data)

    @action(detail=True, methods=["get"])
    def track(self, request, user_id=None):
        """Recent location history (only while retained by policy)."""
        profile = self.get_object()
        points = CourierLocation.objects.filter(courier=profile).order_by("-recorded_at")[:500]
        audit(request.user, "courier.location_viewed", profile.user, request=request)
        return Response([{"latitude": p.location.y, "longitude": p.location.x, "accuracy": p.accuracy, "recorded_at": p.recorded_at} for p in points])


# --------------------------------------------------------------------- operators
@extend_schema(tags=["admin-operators"])
class OperatorAdminViewSet(mixins.ListModelMixin, AdminViewSet):
    serializer_class = OperatorSerializer
    search_fields = ["phone", "full_name"]

    def get_queryset(self):
        qs = User.objects.filter(role__in=[Role.OPERATOR, Role.ADMIN, Role.SUPERADMIN]).order_by("full_name")
        return qs

    @extend_schema(request=OperatorCreateSerializer, responses=OperatorSerializer)
    def create(self, request):
        from django.contrib.auth.password_validation import validate_password

        ser = OperatorCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        if d["role"] == Role.ADMIN and request.user.role != Role.SUPERADMIN:
            raise Conflict("Only a super administrator can create administrators.", "FORBIDDEN_ROLE")
        if User.objects.filter(phone=d["phone"]).exists():
            raise Conflict("This phone number is already registered.", "PHONE_IN_USE")
        validate_password(d["password"])
        user = User.objects.create_user(phone=d["phone"], password=d["password"], full_name=d["full_name"], role=d["role"])
        audit(request.user, "staff.created", user, request=request, metadata={"role": d["role"]})
        return Response(OperatorSerializer(user).data, status=status.HTTP_201_CREATED)

    def _set_active(self, request, pk, active):
        user = self.get_queryset().filter(pk=pk).first()
        if user is None:
            raise NotFound()
        if user.role == Role.SUPERADMIN or (user.role == Role.ADMIN and request.user.role != Role.SUPERADMIN) or user.pk == request.user.pk:
            raise Conflict("You cannot change this account.", "FORBIDDEN_TARGET")
        user.is_active = active
        user.save(update_fields=["is_active"])
        if not active:
            revoke_sessions(user, reason="deactivated")
        audit(request.user, "staff.activated" if active else "staff.deactivated", user, request=request)
        return Response(OperatorSerializer(user).data)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        return self._set_active(request, pk, True)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        return self._set_active(request, pk, False)


# ----------------------------------------------------------------------- catalog
@extend_schema(tags=["admin-catalog"])
class CategoryAdminViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdmin]
    serializer_class = AdminCategorySerializer
    search_fields = ["name"]
    ordering = ["sort_order", "name"]

    def get_queryset(self):
        return Category.objects.annotate(product_count=Count("products"))

    def perform_create(self, serializer):
        if not serializer.validated_data.get("slug"):
            serializer.validated_data["slug"] = slugify(serializer.validated_data["name"])[:140] or "category"
        serializer.save()

    def perform_destroy(self, instance):
        if instance.products.exists():
            instance.is_active = False
            instance.save(update_fields=["is_active", "updated_at"])
        else:
            instance.delete()


@extend_schema(tags=["admin-catalog"])
class ProductAdminViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdmin]
    serializer_class = AdminProductSerializer
    search_fields = ["name", "sku"]
    filterset_fields = ["category", "is_active", "is_featured"]
    ordering_fields = ["price", "volume_liters", "created_at", "sort_order", "name"]
    ordering = ["sort_order", "volume_liters"]

    def get_queryset(self):
        return products_with_availability(Product.objects.all())

    def perform_destroy(self, instance):
        # Products referenced by orders are only deactivated (orders keep snapshots anyway).
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])

    @extend_schema(request=ProductImageUploadSerializer, responses=ProductImageUploadSerializer)
    @action(detail=True, methods=["post"], url_path="images")
    def upload_image(self, request, pk=None):
        product = self.get_object()
        ser = ProductImageUploadSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(product=product)
        return Response(ser.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["delete"], url_path=r"images/(?P<image_id>[0-9a-f-]+)")
    def delete_image(self, request, pk=None, image_id=None):
        ProductImage.objects.filter(product_id=pk, pk=image_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------- inventory
@extend_schema(tags=["admin-inventory"])
class WarehouseAdminViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdmin]
    serializer_class = WarehouseSerializer
    queryset = Warehouse.objects.all()
    search_fields = ["name", "code"]

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])


@extend_schema(tags=["admin-inventory"])
class StockAdminViewSet(mixins.ListModelMixin, mixins.UpdateModelMixin, AdminViewSet):
    serializer_class = StockSerializer
    filterset_fields = ["warehouse", "product"]
    search_fields = ["product__name", "product__sku"]
    ordering = ["product__name"]

    def get_queryset(self):
        return Stock.objects.select_related("product", "warehouse")

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["default_threshold"] = SystemSettings.load().default_low_stock_threshold
        return ctx

    @extend_schema(request=StockOperationSerializer, responses=StockMovementSerializer)
    @action(detail=False, methods=["post"])
    def operation(self, request):
        ser = StockOperationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        op, wh, product, qty, note = d["operation"], d["warehouse"], d["product"], d["quantity"], d["note"]
        if op == "RECEIVE":
            m = inventory.receive(wh, product, qty, request.user, note)
        elif op == "ADJUST":
            m = inventory.adjust(wh, product, qty, request.user, note)
        elif op == "RETURN":
            m = inventory.return_stock(wh, product, qty, request.user, note=note)
        else:
            m = inventory.write_off(wh, product, qty, op, request.user, note)
        audit(request.user, f"inventory.{op.lower()}", m.stock, request=request, metadata={"quantity": qty, "note": note})
        return Response(StockMovementSerializer(m).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"])
    def movements(self, request):
        qs = StockMovement.objects.select_related("stock__product", "stock__warehouse", "order", "actor")
        for param, field in (("warehouse", "stock__warehouse_id"), ("product", "stock__product_id"), ("type", "movement_type"), ("order", "order_id")):
            if request.query_params.get(param):
                qs = qs.filter(**{field: request.query_params[param]})
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(StockMovementSerializer(page, many=True).data)


# ------------------------------------------------------------------------ orders
@extend_schema(tags=["admin-orders"])
class OrderAdminViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, AdminViewSet):
    permission_classes = [IsOperator]
    search_fields = ["order_number", "customer__phone", "customer__full_name"]
    filterset_fields = {
        "status": ["exact", "in"], "payment_method": ["exact"], "payment_status": ["exact"], "customer": ["exact"],
        "courier": ["exact"], "is_flagged": ["exact"], "delivery_review": ["exact"], "created_at": ["gte", "lte"],
    }
    ordering_fields = ["created_at", "total_amount", "status"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return Order.objects.select_related("customer", "courier", "warehouse").prefetch_related("items", "history", "payments")

    def get_serializer_class(self):
        return AdminOrderDetailSerializer if self.action == "retrieve" else AdminOrderListSerializer

    def _detail(self, pk):
        return Response(AdminOrderDetailSerializer(self.get_queryset().get(pk=pk)).data)

    def _require_admin(self, request):
        if request.user.role not in Role.admin_roles():
            raise Forbidden("Administrator access required.")

    @extend_schema(request=AssignSerializer)
    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        self._require_admin(request)
        ser = AssignSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        admin_assign(pk, ser.validated_data["courier_id"], request.user, ser.validated_data["comment"])
        audit(request.user, "order.assigned", Order(pk=pk), request=request, metadata={"courier_id": str(ser.validated_data["courier_id"])})
        return self._detail(pk)

    @extend_schema(request=CancelSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        self._require_admin(request)
        ser = CancelSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        order_services.cancel_order(pk, request.user, ser.validated_data["reason"])
        audit(request.user, "order.cancelled", Order(pk=pk), request=request, metadata=ser.validated_data)
        return self._detail(pk)

    @extend_schema(request=StatusActionSerializer)
    @action(detail=True, methods=["post"], url_path="status")
    def status_action(self, request, pk=None):
        self._require_admin(request)
        ser = StatusActionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        act = ser.validated_data["action"]
        {"preparing": order_services.set_preparing, "ready": order_services.set_ready, "returned": order_services.mark_returned}[act](pk, request.user)
        audit(request.user, f"order.{act}", Order(pk=pk), request=request)
        return self._detail(pk)


@extend_schema(tags=["admin-payments"])
class PaymentAdminViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, AdminViewSet):
    serializer_class = AdminPaymentSerializer
    filterset_fields = ["method", "status", "collected_by"]
    search_fields = ["order__order_number", "order__customer__full_name", "order__customer__phone", "external_service_id", "provider_order_id"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return Payment.objects.select_related("order__customer", "collected_by").prefetch_related("events")


@extend_schema(tags=["admin-delivery"])
class DeliveryProofAdminViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, AdminViewSet):
    serializer_class = DeliveryProofSerializer
    filterset_fields = ["result", "review_status", "courier", "order"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return DeliveryProof.objects.select_related("order", "courier")

    @action(detail=True, methods=["get"])
    def photo(self, request, pk=None):
        proof = self.get_object()
        if not proof.photo:
            raise NotFound("This delivery has no photo.")
        audit(request.user, "delivery.proof_photo_viewed", proof, request=request)
        resp = FileResponse(proof.photo.open("rb"), content_type="image/jpeg")
        resp["Cache-Control"] = "private, no-store"
        return resp

    @extend_schema(request=ReviewSerializer)
    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        ser = ReviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        proof = review_proof(pk, request.user, ser.validated_data["approve"], ser.validated_data["comment"])
        return Response(DeliveryProofSerializer(proof).data)


@extend_schema(tags=["admin-ratings"])
class RatingAdminViewSet(mixins.ListModelMixin, AdminViewSet):
    serializer_class = AdminRatingSerializer
    filterset_fields = ["stars", "courier"]
    search_fields = ["order__order_number", "customer__full_name", "courier__full_name", "comment"]
    ordering = ["-created_at"]
    queryset = Rating.objects.select_related("order", "customer", "courier")


@extend_schema(tags=["admin-marketing"])
class AdvertisementAdminViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAdmin]
    serializer_class = AdminAdvertisementSerializer
    queryset = Advertisement.objects.all()
    filterset_fields = ["audience", "is_active"]
    search_fields = ["title"]


@extend_schema(tags=["admin-marketing"])
class BroadcastAdminViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, AdminViewSet):
    serializer_class = BroadcastSerializer
    queryset = Broadcast.objects.all()
    filterset_fields = ["status", "audience"]

    def perform_create(self, serializer):
        b = serializer.save(created_by=self.request.user, status=Broadcast.Status.DRAFT)
        audit(self.request.user, "broadcast.created", b, request=self.request)

    @extend_schema(request=None, responses=BroadcastSerializer)
    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        """Send now, or schedule if ``scheduled_at`` is in the future. Runs in Celery."""
        from django.utils import timezone

        from apps.notifications.tasks import send_broadcast

        with transaction.atomic():
            b = Broadcast.objects.select_for_update().get(pk=pk)
            if b.status not in (Broadcast.Status.DRAFT, Broadcast.Status.SCHEDULED):
                raise Conflict("Broadcast already sent.", "ALREADY_SENT")
            b.status = Broadcast.Status.SCHEDULED
            b.save(update_fields=["status", "updated_at"])
            if not b.scheduled_at or b.scheduled_at <= timezone.now():
                transaction.on_commit(lambda: send_broadcast.delay(str(b.id)))
        audit(request.user, "broadcast.sent", b, request=request)
        b.refresh_from_db()
        return Response(BroadcastSerializer(b).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        updated = Broadcast.objects.filter(pk=pk, status__in=[Broadcast.Status.DRAFT, Broadcast.Status.SCHEDULED]).update(status=Broadcast.Status.CANCELLED)
        if not updated:
            raise Conflict("Broadcast cannot be cancelled.", "NOT_CANCELLABLE")
        return Response(BroadcastSerializer(Broadcast.objects.get(pk=pk)).data)

    @action(detail=False, methods=["get"], url_path="audience-count")
    def audience_count(self, request):
        from apps.notifications.tasks import _audience_qs

        b = Broadcast(audience=request.query_params.get("audience", "CUSTOMERS"))
        if b.audience == Broadcast.Audience.SELECTED:
            return Response({"count": None})
        return Response({"count": _audience_qs(b).count()})


@extend_schema(tags=["admin-audit"])
class AuditLogViewSet(mixins.ListModelMixin, AdminViewSet):
    serializer_class = AuditLogSerializer
    filterset_fields = ["action", "target_type", "target_id", "actor"]
    search_fields = ["action", "target_id"]
    queryset = AuditLog.objects.select_related("actor")


class SettingsView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(tags=["admin-settings"], responses=SystemSettingsSerializer)
    def get(self, request):
        return Response(SystemSettingsSerializer(SystemSettings.load()).data)

    @extend_schema(tags=["admin-settings"], request=SystemSettingsSerializer, responses=SystemSettingsSerializer)
    def patch(self, request):
        obj = SystemSettings.objects.get_or_create(id=1)[0]
        ser = SystemSettingsSerializer(obj, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        audit(request.user, "settings.updated", obj, request=request, metadata={"fields": list(request.data.keys())})
        return Response(ser.data)


class LiveMapView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(tags=["admin-live"], responses=None)
    def get(self, request):
        return Response(live_map_snapshot())


class AnalyticsView(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(tags=["admin-analytics"], responses=None)
    def get(self, request, report):
        r = analytics.parse_range(request.query_params)
        fmt = request.query_params.get("export")
        if report == "overview":
            data = analytics.overview(r)
        elif report == "sales":
            data = analytics.sales(r, request.query_params.get("granularity", "day"))
            if fmt in ("csv", "xlsx"):
                return export_rows(data["series"], f"sales-{r.label}", fmt)
        elif report == "couriers":
            data = analytics.couriers(r)
            if fmt in ("csv", "xlsx"):
                return export_rows(data, f"couriers-{r.label}", fmt)
            data = {"range": r.as_dict(), "couriers": data}
        elif report == "customers":
            data = analytics.customers(r)
        elif report == "inventory":
            data = analytics.inventory(r)
            if fmt in ("csv", "xlsx"):
                return export_rows(data["stock"], f"inventory-{r.label}", fmt)
        else:
            raise NotFound("Unknown report.")
        return Response(data)
