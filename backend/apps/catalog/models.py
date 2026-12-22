from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q

from apps.common.models import UUIDModel


class Category(UUIDModel):
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="categories/", null=True, blank=True)
    sort_order = models.IntegerField(default=0, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class ActiveProductQuerySet(models.QuerySet):
    def purchasable(self):
        return self.filter(is_active=True, category__is_active=True)


class Product(UUIDModel):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    description = models.TextField(blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    volume_liters = models.DecimalField(max_digits=7, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    weight_kg = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True,
        help_text="Shipping weight; defaults to volume (1 L water ~ 1 kg) when empty.",
    )
    price = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    discount_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="UZS")
    image = models.ImageField(upload_to="products/", null=True, blank=True)
    sku = models.CharField(max_length=64, unique=True)
    is_active = models.BooleanField(default=True, db_index=True)
    is_featured = models.BooleanField(default=False, db_index=True)
    sort_order = models.IntegerField(default=0)

    objects = ActiveProductQuerySet.as_manager()

    class Meta:
        ordering = ["sort_order", "volume_liters", "name"]
        indexes = [models.Index(fields=["category", "is_active"]), models.Index(fields=["volume_liters"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(discount_price__isnull=True) | Q(discount_price__lt=F("price")),
                name="discount_below_price",
            ),
            models.CheckConstraint(condition=Q(price__gte=0), name="price_non_negative"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.volume_liters} L)"

    @property
    def effective_price(self) -> Decimal:
        return self.discount_price if self.discount_price is not None else self.price

    @property
    def shipping_weight_kg(self) -> Decimal:
        return self.weight_kg if self.weight_kg is not None else self.volume_liters


class ProductImage(UUIDModel):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="products/gallery/")
    alt_text = models.CharField(max_length=200, blank=True)
    sort_order = models.IntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "created_at"]
