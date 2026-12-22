"""Demo catalogue, warehouse and people for local work and the integration test.

    python manage.py seed_demo

Refuses to run in production. Running it again only tops the stock back up.
"""

from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Role, User
from apps.catalog.models import Category, Product
from apps.common.geo import make_point
from apps.couriers.models import CourierProfile
from apps.couriers.services import create_courier
from apps.inventory.models import Stock, Warehouse
from apps.inventory.services import receive

ADMIN_PHONE = "+998900000000"
ADMIN_PASSWORD = "Volidam-demo-2026"
COURIER_PHONE = "+998900000002"
STOCK = 200

PRODUCTS = [
    # category, slug, name, litres, price, discount price, featured
    ("Katta idishlar", "volidam-19", "Volidam suvi", "18.9", "18000", None, True),
    ("Katta idishlar", "volidam-10", "Volidam suvi", "10", "12000", "10000", True),
    ("Kichik idishlar", "volidam-5", "Volidam suvi", "5", "7000", None, False),
    ("Kichik idishlar", "volidam-1-5", "Volidam suvi", "1.5", "3500", None, False),
    ("Kichik idishlar", "volidam-0-5", "Volidam suvi, gazlangan", "0.5", "2500", None, False),
]


class Command(BaseCommand):
    help = "Create demo data for development."

    @transaction.atomic
    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError("seed_demo works only with DEBUG=True.")
        admin = User.objects.filter(phone=ADMIN_PHONE).first() or User.objects.create_user(
            phone=ADMIN_PHONE, password=ADMIN_PASSWORD, full_name="Demo admin", role=Role.ADMIN,
        )
        if not CourierProfile.objects.filter(user__phone=COURIER_PHONE).exists():
            create_courier(full_name="Demo kuryer", phone=COURIER_PHONE, created_by=admin)
        warehouse, _ = Warehouse.objects.get_or_create(
            code="DEMO", defaults={"name": "Demo ombor", "location": make_point(41.3111, 69.2797)},
        )
        for order, (category_name, slug, name, volume, price, discount, featured) in enumerate(PRODUCTS):
            category, _ = Category.objects.get_or_create(
                slug=category_name.lower().replace(" ", "-"), defaults={"name": category_name, "sort_order": order},
            )
            product, _ = Product.objects.get_or_create(slug=slug, defaults={
                "name": name, "category": category, "volume_liters": Decimal(volume), "price": Decimal(price),
                "discount_price": discount and Decimal(discount), "sku": slug.upper(), "is_featured": featured, "sort_order": order,
                "description": "Tozalangan ichimlik suvi. Salqin joyda, quyosh nuri tushmaydigan yerda saqlang.",
            })
            stock = Stock.objects.filter(warehouse=warehouse, product=product).first()
            missing = STOCK - (stock.quantity if stock else 0)
            if missing > 0:
                receive(warehouse, product, missing)
        self.stdout.write(self.style.SUCCESS(f"Demo data ready. Admin: {ADMIN_PHONE} / {ADMIN_PASSWORD}, courier: {COURIER_PHONE}"))
