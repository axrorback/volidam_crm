"""Secure provisioning of admin/operator accounts (public admin signup is disabled).

Usage:
    python manage.py create_staff --phone +998901234567 --name "Ali Valiyev" --role ADMIN
The password is read interactively (or from VOLIDAM_STAFF_PASSWORD).
"""

import getpass
import os

from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Role, User
from apps.accounts.phone import InvalidPhoneNumber, normalize_phone


class Command(BaseCommand):
    help = "Create or update an OPERATOR / ADMIN / SUPERADMIN account."

    def add_arguments(self, parser):
        parser.add_argument("--phone", required=True)
        parser.add_argument("--name", required=True)
        parser.add_argument("--role", choices=[r.value for r in Role if r.value in Role.staff_roles()], default="ADMIN")

    def handle(self, *args, **opts):
        try:
            phone = normalize_phone(opts["phone"])
        except InvalidPhoneNumber as exc:
            raise CommandError(str(exc)) from exc
        password = os.environ.get("VOLIDAM_STAFF_PASSWORD") or getpass.getpass("Password: ")
        user = User.objects.filter(phone=phone).first()
        validate_password(password, user)
        if user is None:
            user = User(phone=phone)
        user.full_name = opts["name"]
        user.role = opts["role"]
        user.is_superuser = opts["role"] == Role.SUPERADMIN
        user.is_active = True
        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS(f"{user.role} account ready for {phone}"))
