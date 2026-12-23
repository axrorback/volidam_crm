from django.conf import settings
from django.utils.module_loading import import_string

from .base import ClickPaymentGateway


def get_gateway() -> ClickPaymentGateway:
    return import_string(settings.CLICK_GATEWAY)()
