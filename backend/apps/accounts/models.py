from __future__ import annotations

import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone

from .phone import normalize_phone


class Role(models.TextChoices):
    CUSTOMER = "CUSTOMER", "Customer"
    COURIER = "COURIER", "Courier"
    OPERATOR = "OPERATOR", "Support operator"
    ADMIN = "ADMIN", "Administrator"
    SUPERADMIN = "SUPERADMIN", "Super administrator"

    @classmethod
    def staff_roles(cls) -> tuple[str, ...]:
        return (cls.OPERATOR, cls.ADMIN, cls.SUPERADMIN)

    @classmethod
    def admin_roles(cls) -> tuple[str, ...]:
        return (cls.ADMIN, cls.SUPERADMIN)


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, phone: str, password: str | None = None, **extra):
        phone = normalize_phone(phone)
        extra.setdefault("role", Role.CUSTOMER)
        user = self.model(phone=phone, **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, phone: str, password: str | None = None, **extra):
        extra["role"] = Role.SUPERADMIN
        extra["is_superuser"] = True
        if not password:
            raise ValueError("Superusers must have a password.")
        return self.create_user(phone, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=20, unique=True)
    full_name = models.CharField(max_length=150, blank=True)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.CUSTOMER, db_index=True)
    avatar = models.ImageField(upload_to="avatars/%Y/%m/", null=True, blank=True)
    is_active = models.BooleanField(default=True)
    date_joined = models.DateTimeField(default=timezone.now, db_index=True)

    objects = UserManager()

    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        indexes = [models.Index(fields=["role", "is_active"])]

    def __str__(self) -> str:
        return f"{self.full_name or self.phone} ({self.role})"

    @property
    def is_staff(self) -> bool:  # Django admin access
        return self.role in Role.admin_roles()

    @property
    def is_customer(self) -> bool:
        return self.role == Role.CUSTOMER

    @property
    def is_courier(self) -> bool:
        return self.role == Role.COURIER

    @property
    def is_operator_or_admin(self) -> bool:
        return self.role in Role.staff_roles()

    def has_perm(self, perm, obj=None) -> bool:
        return self.is_active and self.role == Role.SUPERADMIN or super().has_perm(perm, obj)

    def has_module_perms(self, app_label) -> bool:
        return self.is_active and self.role == Role.SUPERADMIN or super().has_module_perms(app_label)
