from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsCustomer

from . import services
from .serializers import CartItemAddSerializer, CartItemUpdateSerializer, CartProductQuantitySerializer, serialize_summary


def cart_response(request, http_status=status.HTTP_200_OK):
    return Response(serialize_summary(services.price_cart(services.get_cart(request.user)), request), status=http_status)


class CartView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(tags=["cart"], responses=None)
    def get(self, request):
        return cart_response(request)


class CartItemsView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(tags=["cart"], request=CartItemAddSerializer, responses=None)
    def post(self, request):
        ser = CartItemAddSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.add_item(request.user, ser.validated_data["product_id"], ser.validated_data["quantity"])
        return cart_response(request, status.HTTP_201_CREATED)


class CartItemDetailView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(tags=["cart"], request=CartItemUpdateSerializer, responses=None)
    def patch(self, request, item_id):
        ser = CartItemUpdateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.update_item(request.user, item_id, ser.validated_data["quantity"])
        return cart_response(request)

    @extend_schema(tags=["cart"], responses=None)
    def delete(self, request, item_id):
        services.remove_item(request.user, item_id)
        return cart_response(request)


class CartProductView(APIView):
    """Set the quantity of one product. Used by quantity steppers: repeating a call changes nothing."""

    permission_classes = [IsCustomer]

    @extend_schema(tags=["cart"], request=CartProductQuantitySerializer, responses=None)
    def put(self, request, product_id):
        ser = CartProductQuantitySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.set_product_quantity(request.user, product_id, ser.validated_data["quantity"])
        return cart_response(request)


class CartClearView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(tags=["cart"], responses=None)
    def delete(self, request):
        services.clear(request.user)
        return cart_response(request)
