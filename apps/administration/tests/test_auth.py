from io import StringIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from apps.administration.models import AdminCredential
from apps.administration.services import AdminAuthService
from apps.administration.services.auth_service import MAX_FAILED_ATTEMPTS
from apps.common.constants import RoleEnum
from .base import BASE, AdminTestCase

User = get_user_model()
URL = BASE + "auth/login/"
PASSWORD = "synthetic-Pass-2026"


class AdminLoginTests(AdminTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        AdminAuthService.set_credentials(self.admin, "Chief", PASSWORD)
        self.client.force_authenticate(None)

    def login(self, username="chief", password=PASSWORD):
        return self.client.post(URL, {"username": username, "password": password}, format="json")

    def test_valid_credentials_return_tokens_that_open_the_console(self):
        response = self.login(username="  CHIEF ")
        self.assertEqual(response.status_code, 200, response.data)
        data = response.data["data"]
        self.assertEqual(data["user"]["role_key"], RoleEnum.ADMIN)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {data['tokens']['access']}")
        self.assertEqual(self.client.get(BASE + "stats/").status_code, 200)
        self.assertIsNotNone(AdminCredential.objects.get().last_login_at)

    def test_password_is_stored_hashed(self):
        stored = AdminCredential.objects.get().password
        self.assertNotIn(PASSWORD, stored)
        self.assertTrue(stored.startswith("pbkdf2_") or stored.startswith("argon2"))

    def test_wrong_password_and_unknown_user_share_one_message(self):
        wrong, unknown = self.login(password="nope-nope"), self.login(username="ghost")
        self.assertEqual((wrong.status_code, unknown.status_code), (401, 401))
        self.assertEqual(wrong.data["message"], unknown.data["message"])
        self.assertNotIn("tokens", str(wrong.data))

    def test_missing_fields_are_rejected(self):
        self.assertEqual(self.client.post(URL, {"username": "chief"}, format="json").status_code, 400)

    def test_repeated_failures_lock_the_account(self):
        for _ in range(MAX_FAILED_ATTEMPTS):
            self.assertEqual(self.login(password="nope-nope").status_code, 401)
        locked = self.login()
        self.assertEqual(locked.status_code, 403)
        self.assertIn("Too many failed attempts", locked.data["message"])
        AdminCredential.objects.update(locked_until=timezone.now())
        self.assertEqual(self.login().status_code, 200)

    def test_deactivated_or_demoted_accounts_cannot_sign_in(self):
        self.admin.is_active = False
        self.admin.save(update_fields=["is_active"])
        self.assertEqual(self.login().status_code, 401)
        self.admin.is_active, self.admin.role = True, self.customer.role
        self.admin.save(update_fields=["is_active", "role"])
        self.assertEqual(self.login().status_code, 401)


class CreateAdminCredentialTests(AdminTestCase):
    def run_command(self, **options):
        call_command("create_admin", stdout=StringIO(), **options)

    def test_creates_username_administrator(self):
        self.admin.delete()
        self.run_command(username="Admin", password=PASSWORD)
        user = User.objects.get(admin_credential__username="admin")
        self.assertEqual((user.role.role_key, user.phone), (RoleEnum.ADMIN, None))
        self.assertTrue(user.email.endswith(".invalid"))
        self.assertEqual(AdminAuthService.authenticate("admin", PASSWORD), user)

    def test_rerun_updates_password_for_the_same_administrator(self):
        self.run_command(phone=self.admin.phone, username="admin", password=PASSWORD)
        self.run_command(username="admin", password="another-Pass-2026")
        self.assertEqual(User.objects.filter(role__role_key=RoleEnum.ADMIN).count(), 1)
        self.assertEqual(AdminAuthService.authenticate("admin", "another-Pass-2026"), self.admin)

    def test_rejects_weak_or_missing_passwords_and_second_admins(self):
        for options in (
            {"username": "admin"},
            {"username": "admin", "password": "short"},
            {"username": "a!", "password": PASSWORD},
        ):
            with self.assertRaises(CommandError):
                self.run_command(phone=self.admin.phone, **options)
        with self.assertRaises(CommandError):
            self.run_command(username="second", password=PASSWORD)
        self.assertEqual(AdminCredential.objects.count(), 0)
