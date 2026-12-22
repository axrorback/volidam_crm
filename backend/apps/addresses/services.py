from __future__ import annotations

from django.db import transaction

from apps.common.exceptions import ServiceError
from apps.common.geo import make_point

from .models import Address

MAX_ADDRESSES = 20


@transaction.atomic
def create_address(customer, data: dict) -> Address:
    if Address.objects.filter(customer=customer, is_deleted=False).count() >= MAX_ADDRESSES:
        raise ServiceError("Address limit reached.", "ADDRESS_LIMIT")
    data = dict(data)
    lat, lng = data.pop("latitude"), data.pop("longitude")
    is_default = data.pop("is_default", False) or not Address.objects.filter(customer=customer, is_deleted=False).exists()
    if is_default:
        Address.objects.filter(customer=customer, is_default=True).update(is_default=False)
    return Address.objects.create(customer=customer, location=make_point(lat, lng), is_default=is_default, **data)


@transaction.atomic
def update_address(address: Address, data: dict) -> Address:
    data = dict(data)
    if "latitude" in data or "longitude" in data:
        address.location = make_point(data.pop("latitude", address.latitude), data.pop("longitude", address.longitude))
    if data.pop("is_default", False):
        Address.objects.filter(customer=address.customer, is_default=True).exclude(pk=address.pk).update(is_default=False)
        address.is_default = True
    for field, value in data.items():
        setattr(address, field, value)
    address.save()
    return address


@transaction.atomic
def delete_address(address: Address) -> None:
    # Soft delete: historic orders keep their own snapshot, but we keep the row
    # so admins can still inspect the original pin.
    was_default = address.is_default
    address.is_deleted = True
    address.is_default = False
    address.save(update_fields=["is_deleted", "is_default", "updated_at"])
    if was_default:
        nxt = Address.objects.filter(customer=address.customer, is_deleted=False).order_by("-created_at").first()
        if nxt:
            nxt.is_default = True
            nxt.save(update_fields=["is_default", "updated_at"])
