from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, viewsets
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from .filters import ProductFilter
from .models import Category
from .selectors import customer_products, popular_products, recently_purchased
from .serializers import CategorySerializer, ProductSerializer


@extend_schema(tags=["catalog"])
class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    """Purchasable products. Inactive products/categories are never listed."""

    serializer_class = ProductSerializer
    permission_classes = [permissions.AllowAny]
    filterset_class = ProductFilter
    search_fields = ["name", "description", "sku", "category__name"]
    ordering_fields = ["price", "volume_liters", "created_at", "sort_order", "name"]
    ordering = ["sort_order", "volume_liters"]

    def get_queryset(self):
        return customer_products()


@extend_schema(tags=["catalog"])
class CategoryListView(ListAPIView):
    serializer_class = CategorySerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None
    filter_backends: list = []

    def get_queryset(self):
        return Category.objects.filter(is_active=True).annotate(
            n=Count("products", filter=Q(products__is_active=True))
        ).filter(n__gt=0).order_by("sort_order", "name")  # Meta.ordering is ignored in GROUP BY queries


@extend_schema(tags=["catalog"])
class FeaturedProductsView(ListAPIView):
    serializer_class = ProductSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None
    filter_backends: list = []

    def get_queryset(self):
        return customer_products().filter(is_featured=True)[:20]


class HomeFeedView(APIView):
    """Everything the marketplace home screen needs in one round trip."""

    permission_classes = [permissions.AllowAny]

    @extend_schema(tags=["catalog"], responses=None)
    def get(self, request):
        from apps.advertisements.selectors import active_banners_for
        from apps.advertisements.serializers import BannerSerializer

        ctx = {"request": request}
        user = request.user if request.user.is_authenticated else None
        data = {
            "banners": BannerSerializer(active_banners_for(user, "customer"), many=True, context=ctx).data,
            "categories": CategorySerializer(CategoryListView().get_queryset(), many=True, context=ctx).data,
            "featured": ProductSerializer(customer_products().filter(is_featured=True)[:10], many=True, context=ctx).data,
            "discounts": ProductSerializer(customer_products().filter(discount_price__isnull=False)[:10], many=True, context=ctx).data,
            "popular": ProductSerializer(popular_products(10), many=True, context=ctx).data,
            "recently_purchased": ProductSerializer(recently_purchased(user), many=True, context=ctx).data if user and user.is_customer else [],
        }
        return Response(data)
