import pytest
from django.core.management import CommandError, call_command

from apps.catalog.models import Product
from apps.inventory.models import Stock

pytestmark = pytest.mark.django_db


def test_seed_can_run_twice(settings):
    settings.DEBUG = True
    call_command("seed_demo")
    call_command("seed_demo")
    assert Product.objects.count() == 5
    assert set(Stock.objects.values_list("quantity", flat=True)) == {200}


def test_seed_refuses_production(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("seed_demo")
