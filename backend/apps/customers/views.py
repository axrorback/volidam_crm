from django.db.models import Count, Q, Sum
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.serializers import UserUpdateSerializer
from apps.addresses.serializers import AddressSerializer
from apps.common.permissions import IsCustomer


class CustomerProfileSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    phone = serializers.CharField()
    avatar = serializers.ImageField(allow_null=True)
    date_joined = serializers.DateTimeField()
    membership_days = serializers.IntegerField()
    completed_orders = serializers.IntegerField()
    total_spent = serializers.DecimalField(max_digits=14, decimal_places=2)
    balance = serializers.DecimalField(max_digits=14, decimal_places=2, help_text="Negative: debt. Positive: paid in advance")
    addresses = AddressSerializer(many=True)


def build_profile(user, request=None) -> dict:
    from apps.orders.models import Order, OrderStatus
    from apps.payments.balance import customer_balance

    stats = Order.objects.filter(customer=user).aggregate(
        completed=Count("id", filter=Q(status=OrderStatus.DELIVERED)),
        spent=Sum("total_amount", filter=Q(status=OrderStatus.DELIVERED)),
    )
    avatar = request.build_absolute_uri(user.avatar.url) if (user.avatar and request) else None
    return {
        "id": user.id,
        "full_name": user.full_name,
        "phone": user.phone,
        "avatar": avatar,
        "date_joined": user.date_joined,
        "membership_days": (timezone.now() - user.date_joined).days,
        "completed_orders": stats["completed"] or 0,
        "total_spent": stats["spent"] or 0,
        "balance": str(customer_balance(user.pk)),
        "addresses": AddressSerializer(user.addresses.filter(is_deleted=False), many=True).data,
    }


class CustomerProfileView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(responses=CustomerProfileSerializer, tags=["customers"])
    def get(self, request):
        return Response(build_profile(request.user, request))

    @extend_schema(request=UserUpdateSerializer, responses=CustomerProfileSerializer, tags=["customers"])
    def patch(self, request):
        ser = UserUpdateSerializer(request.user, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(build_profile(request.user, request))
