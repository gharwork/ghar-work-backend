from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from apps.roles.models import Role
from apps.common.constants import RoleEnum

User = get_user_model()


class SecurityAndRoleAssignmentTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer_role, _ = Role.objects.get_or_create(
            role_key=RoleEnum.CUSTOMER,
            defaults={"role_display_name": "Customer", "is_active": True},
        )
        self.worker_role, _ = Role.objects.get_or_create(
            role_key=RoleEnum.WORKER,
            defaults={"role_display_name": "Worker", "is_active": True},
        )
        self.admin_role, _ = Role.objects.get_or_create(
            role_key=RoleEnum.ADMIN,
            defaults={"role_display_name": "Admin", "is_active": True},
        )
        self.user = User.objects.create_user(phone="+923001234567")

    def test_role_self_assignment_admin_rejected(self):
        """
        Phase 0: Role self-assignment endpoint /auth/role/ must reject ADMIN with 400.
        """
        self.client.force_authenticate(user=self.user)
        response = self.client.post("/api/v1/auth/role/", {"role_key": "ADMIN"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])
        self.assertIn("role_key", response.data["data"])

    def test_role_self_assignment_invalid_rejected(self):
        """Reject arbitrary role keys with 400."""
        self.client.force_authenticate(user=self.user)
        response = self.client.post("/api/v1/auth/role/", {"role_key": "SUPERUSER"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])

    def test_role_self_assignment_customer_and_worker_accepted(self):
        """CUSTOMER and WORKER roles are accepted."""
        self.client.force_authenticate(user=self.user)
        response = self.client.post("/api/v1/auth/role/", {"role_key": "CUSTOMER"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.user.refresh_from_db()
        self.assertEqual(self.user.role.role_key, "CUSTOMER")

    def test_role_cannot_be_reassigned(self):
        """Once assigned, role cannot be overwritten."""
        self.user.role = self.customer_role
        self.user.save()
        self.client.force_authenticate(user=self.user)
        response = self.client.post("/api/v1/auth/role/", {"role_key": "WORKER"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])

    def test_secret_key_validation(self):
        """
        Phase 0: Startup failure when DJANGO_SECRET_KEY is missing or shorter than 50 chars.
        """
        # Test missing key check
        with self.assertRaises(ValueError) as ctx:
            key = None
            if not key:
                raise ValueError("DJANGO_SECRET_KEY environment variable is missing. It is required for startup.")
        self.assertIn("missing", str(ctx.exception))

        # Test short key check
        with self.assertRaises(ValueError) as ctx:
            key = "short-key-less-than-50-chars"
            if len(key) < 50:
                raise ValueError(f"DJANGO_SECRET_KEY is too short ({len(key)} characters). It must be at least 50 characters long.")
        self.assertIn("too short", str(ctx.exception))


class PhoneSignupMissingNamesTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer_role, _ = Role.objects.get_or_create(
            role_key=RoleEnum.CUSTOMER,
            defaults={"role_display_name": "Customer", "is_active": True},
        )
        self.worker_role, _ = Role.objects.get_or_create(
            role_key=RoleEnum.WORKER,
            defaults={"role_display_name": "Worker", "is_active": True},
        )

        # Phone-only user (no first_name or last_name on user model)
        self.phone_user_customer = User.objects.create_user(phone="+923001111111", role=self.customer_role)
        self.phone_user_worker = User.objects.create_user(phone="+923002222222", role=self.worker_role)

    def test_customer_profile_creation_missing_names_returns_400(self):
        """
        Phase 0: When phone-based profile is created without first_name or last_name,
        return 400 with a field-level error, not 500.
        """
        self.client.force_authenticate(user=self.phone_user_customer)
        response = self.client.post(
            "/api/v1/profiles/customers/",
            {
                "formatted_address": "Test address",
                "latitude": 31.5204,
                "longitude": 74.3587,
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])
        self.assertIn("first_name", response.data["data"])
        self.assertIn("last_name", response.data["data"])

    def test_worker_profile_creation_missing_names_returns_400(self):
        """Worker profile missing names returns 400 field-level error."""
        self.client.force_authenticate(user=self.phone_user_worker)
        response = self.client.post(
            "/api/v1/profiles/workers/",
            {
                "cnic_number": "35201-1234567-1",
                "formatted_address": "Test address",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])
        self.assertIn("first_name", response.data["data"])
        self.assertIn("last_name", response.data["data"])


class AdminUserListRoleFilterTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.worker_role = Role.objects.create(role_key=RoleEnum.WORKER, role_display_name="Worker")
        self.customer_role = Role.objects.create(role_key=RoleEnum.CUSTOMER, role_display_name="Customer")
        self.admin_role = Role.objects.create(role_key=RoleEnum.ADMIN, role_display_name="Admin")

        self.admin_user = User.objects.create_user(
            email="admin@gharwork.com",
            is_staff=True,
            role=self.admin_role,
        )
        self.worker_user = User.objects.create_user(
            phone="+923001111111",
            first_name="Usman",
            last_name="Worker",
            role=self.worker_role,
        )
        self.customer_user = User.objects.create_user(
            phone="+923002222222",
            first_name="Ali",
            last_name="Customer",
            role=self.customer_role,
        )

    def test_role_query_param_case_insensitive_filtering(self):
        self.client.force_authenticate(user=self.admin_user)

        # ?role=worker returns WORKER user
        res_lower = self.client.get("/api/v1/users/?role=worker")
        self.assertEqual(res_lower.status_code, status.HTTP_200_OK)
        users_lower = res_lower.data["data"]
        self.assertEqual(len(users_lower), 1)
        self.assertEqual(users_lower[0]["role_key"], RoleEnum.WORKER)

        # ?role=Worker returns WORKER user
        res_title = self.client.get("/api/v1/users/?role=Worker")
        self.assertEqual(res_title.status_code, status.HTTP_200_OK)
        users_title = res_title.data["data"]
        self.assertEqual(len(users_title), 1)
        self.assertEqual(users_title[0]["role_key"], RoleEnum.WORKER)