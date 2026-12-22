from __future__ import annotations

from rest_framework.permissions import BasePermission

from apps.accounts.models import Role


def _role(request) -> str | None:
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated or not user.is_active:
        return None
    return user.role


class IsCustomer(BasePermission):
    message = "Customer account required."

    def has_permission(self, request, view) -> bool:
        return _role(request) == Role.CUSTOMER


class IsCourier(BasePermission):
    """Authenticated, active and *authorized* courier."""

    message = "Authorized courier account required."

    def has_permission(self, request, view) -> bool:
        if _role(request) != Role.COURIER:
            return False
        profile = getattr(request.user, "courier_profile", None)
        return bool(profile and profile.is_authorized)


class IsOperator(BasePermission):
    """Support operators and administrators."""

    message = "Operator access required."

    def has_permission(self, request, view) -> bool:
        return _role(request) in Role.staff_roles()


class IsAdmin(BasePermission):
    message = "Administrator access required."

    def has_permission(self, request, view) -> bool:
        return _role(request) in (Role.ADMIN, Role.SUPERADMIN)


class IsSuperAdmin(BasePermission):
    message = "Super administrator access required."

    def has_permission(self, request, view) -> bool:
        return _role(request) == Role.SUPERADMIN


class IsCustomerOrCourier(BasePermission):
    def has_permission(self, request, view) -> bool:
        return _role(request) in (Role.CUSTOMER, Role.COURIER)
