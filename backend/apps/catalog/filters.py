import django_filters

from .models import Product


class ProductFilter(django_filters.FilterSet):
    category = django_filters.UUIDFilter(field_name="category_id")
    category_slug = django_filters.CharFilter(field_name="category__slug")
    min_price = django_filters.NumberFilter(field_name="price", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="price", lookup_expr="lte")
    volume = django_filters.NumberFilter(field_name="volume_liters")
    min_volume = django_filters.NumberFilter(field_name="volume_liters", lookup_expr="gte")
    max_volume = django_filters.NumberFilter(field_name="volume_liters", lookup_expr="lte")
    in_stock = django_filters.BooleanFilter(method="filter_in_stock")
    featured = django_filters.BooleanFilter(field_name="is_featured")
    discounted = django_filters.BooleanFilter(field_name="discount_price", lookup_expr="isnull", exclude=True)

    class Meta:
        model = Product
        fields: list[str] = []

    def filter_in_stock(self, queryset, name, value):
        if value is None:
            return queryset
        return queryset.filter(available_quantity__gt=0) if value else queryset.filter(available_quantity__lte=0)
