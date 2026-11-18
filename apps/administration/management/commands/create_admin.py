import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework import serializers

from apps.accounts.serializers import normalize_phone
from apps.common.constants import RoleEnum
from apps.common.exceptions import ValidationDomainError
from apps.roles.models import Role
from ...services.auth_service import AdminAuthService, normalize_username

User = get_user_model()
RESERVED_EMAIL_DOMAIN = "admin.gharwork.invalid"
PASSWORD_ENVIRONMENT_VARIABLE = "ADMIN_PASSWORD"


class Command(BaseCommand):
    help = "Create the single administrator, or update its sign-in details."

    def add_arguments(self, parser):
        parser.add_argument("--username", help="Username for the /admin sign-in form.")
        parser.add_argument(
            "--password",
            help=f"Password for --username. Defaults to the {PASSWORD_ENVIRONMENT_VARIABLE} environment variable.",
        )
        parser.add_argument("--phone", help="Phone number for OTP sign-in.")
        parser.add_argument("--email", help="Google account email for sign-in.")
        parser.add_argument("--first-name", default="")
        parser.add_argument("--last-name", default="")
        parser.add_argument(
            "--promote",
            action="store_true",
            help="Allow changing the role of an existing customer or worker account.",
        )

    def identity(self, options):
        username = normalize_username(options.get("username"))
        phone, email = options.get("phone"), options.get("email")
        if not (username or phone or email):
            raise CommandError("Provide --username, --phone or --email.")
        if phone:
            try:
                phone = normalize_phone(phone)
            except serializers.ValidationError as error:
                raise CommandError(f"Invalid phone number: {error.detail[0]}")
        email = email.strip().lower() if email else None
        if username and not (phone or email):
            email = f"{username}@{RESERVED_EMAIL_DOMAIN}"
        return username, phone, email

    def find(self, username, phone, email):
        matches = set()
        if username:
            matches.update(User.objects.filter(admin_credential__username=username))
        if phone:
            matches.update(User.objects.filter(phone=phone))
        if email:
            matches.update(User.objects.filter(email__iexact=email))
        if len(matches) > 1:
            raise CommandError("These sign-in details belong to different accounts.")
        return matches.pop() if matches else None

    def ensure_single(self, user):
        existing = (
            User.objects.filter(role__role_key=RoleEnum.ADMIN)
            .exclude(pk=getattr(user, "pk", None))
            .first()
        )
        if existing:
            raise CommandError(
                f"Account #{existing.pk} is already the administrator. Only one administrator is allowed."
            )

    def save_user(self, user, role, phone, email, options):
        names = {key: options[key] for key in ("first_name", "last_name") if options.get(key)}
        if user is None:
            return User.objects.create_user(
                email=email, phone=phone, role=role, is_active=True, is_verified=True, **names
            )
        current = getattr(user.role, "role_key", None)
        if current not in (None, RoleEnum.ADMIN) and not options["promote"]:
            raise CommandError(
                f"Account #{user.pk} is a {current}. Re-run with --promote to change its role."
            )
        user.role, user.is_active, user.is_verified = role, True, True
        user.phone, user.email = user.phone or phone, user.email or email
        for field, value in names.items():
            setattr(user, field, value)
        user.save()
        return user

    @transaction.atomic
    def handle(self, *args, **options):
        username, phone, email = self.identity(options)
        password = options.get("password") or os.environ.get(PASSWORD_ENVIRONMENT_VARIABLE, "")
        if username and not password:
            raise CommandError(
                f"Provide --password or set {PASSWORD_ENVIRONMENT_VARIABLE} for --username."
            )
        role, _ = Role.objects.get_or_create(
            role_key=RoleEnum.ADMIN, defaults={"role_display_name": RoleEnum.ADMIN.label}
        )
        user = self.find(username, phone, email)
        self.ensure_single(user)
        created = user is None
        user = self.save_user(user, role, phone, email, options)
        if username:
            try:
                AdminAuthService.set_credentials(user, username, password)
            except ValidationDomainError as error:
                raise CommandError(error.message)
        verb = "Created administrator" if created else "Updated administrator"
        self.stdout.write(self.style.SUCCESS(f"{verb} #{user.pk}."))
