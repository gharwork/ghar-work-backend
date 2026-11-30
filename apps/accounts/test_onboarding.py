from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.services.role_service import RoleService
from apps.common.exceptions import ValidationDomainError
from apps.profiles.models import CustomerProfile, WorkerProfile
from apps.roles.models import Role

User = get_user_model()


class OnboardingTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.roles = {
            role: Role.objects.create(role_key=role, role_display_name=role)
            for role in ("CUSTOMER", "WORKER", "ADMIN")
        }
        self.user = User.objects.create_user(phone="+923001234567")

    def me(self):
        self.user.refresh_from_db()
        self.client.force_authenticate(self.user)
        response = self.client.get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, 200)
        return response.data["data"]

    def test_me_requires_authentication(self):
        self.assertEqual(self.client.get("/api/v1/auth/me/").status_code, 401)

    def test_manual_address_and_city_complete_signup_without_gps(self):
        for role in ("CUSTOMER", "WORKER"):
            self.user = User.objects.create_user(email=f"manual-{role}@example.invalid", role=self.roles[role])
            self.me()
            path = f"/api/v1/profiles/{role.lower()}s/"
            body = {"first_name": "Ali", "last_name": "Khan", "address_line": "Mall Road"}
            if role == "WORKER":
                body["cnic_number"] = "35202-1234567-2"
            self.assertEqual(self.client.post(path, body).status_code, 400)
            body["city"] = "Lahore"
            self.assertEqual(self.client.post(path, {**body, "latitude": 31}).status_code, 400)
            saved = self.client.post(path, body)
            self.assertEqual(saved.status_code, 201, saved.data)
            self.assertIsNone(saved.data["data"]["latitude"])
            self.assertEqual(self.me()["onboarding_step"], "ready")

    def test_new_account_and_role_choice_have_authoritative_next_steps(self):
        data = self.me()
        self.assertEqual(data["onboarding_step"], "choose_role")
        self.assertIsNone(data["customer_profile_id"])
        self.assertIsNone(data["worker_profile_id"])
        response = self.client.post("/api/v1/auth/role/", {"role_key": "CUSTOMER"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["onboarding_step"], "complete_profile")
        self.assertEqual(self.me()["onboarding_step"], "complete_profile")

    def test_profile_ids_and_details_survive_new_sessions_for_both_roles(self):
        for index, role in enumerate(("CUSTOMER", "WORKER")):
            with self.subTest(role=role):
                self.user = User.objects.create_user(
                    email=f"{role.lower()}@example.invalid", role=self.roles[role]
                )
                self.me()
                body = {"first_name": "Synthetic", "last_name": role, "address_line": "Model Town", "city": "Lahore", "latitude": 31, "longitude": 74}
                if role == "WORKER":
                    body["cnic_number"] = "35202-1234567-2"
                # Submitted ownership must never override the authenticated owner.
                body["user"] = 999
                response = self.client.post(f"/api/v1/profiles/{role.lower()}s/", body)
                self.assertEqual(response.status_code, 201, response.data)
                profile = response.data["data"]
                self.assertEqual(profile["user"], self.user.pk)
                data = self.me()
                self.assertEqual(data["onboarding_step"], "ready")
                self.assertEqual(data[f"{role.lower()}_profile_id"], profile["id"])
                fetched = self.client.get(f"/api/v1/profiles/{role.lower()}s/{profile['id']}/")
                self.assertEqual(fetched.status_code, 200)
                self.assertEqual(fetched.data["data"]["address_line"], "Model Town")
                self.assertEqual(fetched.data["data"]["city"], "Lahore")
                retry = self.client.post(f"/api/v1/profiles/{role.lower()}s/", body)
                self.assertEqual(retry.data["data"]["id"], profile["id"])

    def test_existing_profile_without_bookings_is_found_and_deleted_profile_resumes_setup(self):
        self.user.role = self.roles["CUSTOMER"]
        self.user.save()
        profile = CustomerProfile.objects.create(user=self.user, first_name="Ali", last_name="Test")
        self.assertEqual(self.me()["customer_profile_id"], profile.pk)
        response = self.client.delete(f"/api/v1/profiles/customers/{profile.pk}/")
        self.assertEqual(response.status_code, 200)
        data = self.me()
        self.assertEqual(data["role_key"], "CUSTOMER")
        self.assertIsNone(data["customer_profile_id"])
        self.assertEqual(data["onboarding_step"], "complete_profile")

    def test_admin_does_not_require_a_customer_or_worker_profile(self):
        self.user.role = self.roles["ADMIN"]
        self.user.save()
        self.assertEqual(self.me()["onboarding_step"], "ready")

    def test_stale_role_selection_cannot_overwrite_another_request(self):
        stale_user = User.objects.get(pk=self.user.pk)
        RoleService(self.user).set_user_role(self.roles["CUSTOMER"])
        with self.assertRaises(ValidationDomainError):
            RoleService(stale_user).set_user_role(self.roles["WORKER"])
        self.assertEqual(self.me()["role_key"], "CUSTOMER")

    def test_worker_cannot_self_verify_during_signup(self):
        self.user.role = self.roles["WORKER"]
        self.user.save()
        self.me()
        response = self.client.post("/api/v1/profiles/workers/", {
            "first_name": "Ali", "last_name": "Test", "cnic_number": "35202-1234567-2",
            "is_verified_worker": True,
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(WorkerProfile.objects.filter(user=self.user).exists())

    def test_repeated_worker_setup_preserves_verification_and_services(self):
        from apps.categories.models import ServiceCategory

        self.user.role = self.roles["WORKER"]
        self.user.save()
        profile = WorkerProfile.objects.create(user=self.user, first_name="Ali", last_name="Test",
                                               cnic_number="35202-1234567-2", is_verified_worker=True)
        category = ServiceCategory.objects.create(service_name="Plumbing", service_key="PLUMBING")
        profile.categories.add(category)
        self.me()
        response = self.client.post("/api/v1/profiles/workers/", {
            "first_name": "Ali", "last_name": "Test", "cnic_number": profile.cnic_number, "latitude": 31, "longitude": 74,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        profile.refresh_from_db()
        self.assertTrue(profile.is_verified_worker)
        self.assertTrue(profile.categories.filter(pk=category.pk).exists())

    @override_settings(SMS_DEV_MODE=True)
    def test_verified_phone_without_a_public_role_cannot_create_an_account(self):
        for index, role in enumerate(("", "ADMIN")):
            phone = f"+92300999000{index}"
            code = self.client.post("/api/v1/auth/phone/request-otp/", {"phone": phone}).data["data"]["dev_otp"]
            response = self.client.post("/api/v1/auth/phone/verify-otp/", {"phone": phone, "code": code, "role_key": role})
            self.assertEqual(response.status_code, 400)
            self.assertFalse(User.objects.filter(phone=phone).exists())

    @override_settings(SMS_DEV_MODE=True)
    @patch("apps.accounts.views.phone_otp_view.SMSService.send_otp")
    def test_phone_login_preserves_identity_and_signup_sets_selected_role(self, send):
        for phone, new in ((self.user.phone, False), ("+923001234568", True)):
            with self.subTest(new=new):
                requested = self.client.post("/api/v1/auth/phone/request-otp/", {"phone": phone})
                self.assertEqual(requested.status_code, 200)
                verified = self.client.post("/api/v1/auth/phone/verify-otp/", {
                    "phone": phone, "code": requested.data["data"]["dev_otp"], **({"role_key": "WORKER"} if new else {}),
                })
                self.assertEqual(verified.status_code, 201 if new else 200)
                result = verified.data["data"]
                self.assertEqual(result["is_new_user"], new)
                self.assertEqual(result["user"]["onboarding_step"], "complete_profile" if new else "choose_role")
                if new:
                    self.assertEqual(result["user"]["role_key"], "WORKER")
                if not new:
                    self.assertEqual(result["user"]["id"], self.user.pk)
                self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {result['tokens']['access']}")
                self.assertEqual(self.client.get("/api/v1/auth/me/").data["data"]["id"], result["user"]["id"])
                self.client.credentials()

    @patch("apps.accounts.views.google_auth_view.config", return_value="synthetic-client")
    @patch("apps.accounts.views.google_auth_view.id_token.verify_oauth2_token")
    def test_google_first_signup_and_returning_login_use_database_state(self, verify, config):
        verify.return_value = {"sub": "synthetic-google", "email": "google@example.invalid", "email_verified": True, "given_name": "Google", "family_name": "Test"}
        for invalid in ("", "ADMIN"):
            rejected = self.client.post("/api/v1/auth/google/", {"id_token": "synthetic", "role_key": invalid})
            self.assertEqual(rejected.status_code, 400)
            self.assertFalse(User.objects.filter(google_id="synthetic-google").exists())
        first = self.client.post("/api/v1/auth/google/", {"id_token": "synthetic", "role_key": "CUSTOMER"})
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data["data"]["user"]["role_key"], "CUSTOMER")
        self.assertEqual(first.data["data"]["user"]["onboarding_step"], "complete_profile")
        self.user = User.objects.get(pk=first.data["data"]["user"]["id"])
        self.user.role = self.roles["CUSTOMER"]
        self.user.save()
        profile = CustomerProfile.objects.create(user=self.user, first_name="Google", last_name="Test", latitude=31, longitude=74)
        again = self.client.post("/api/v1/auth/google/", {"id_token": "synthetic"})
        self.assertEqual(again.status_code, 200)
        self.assertFalse(again.data["data"]["is_new_user"])
        self.assertEqual(again.data["data"]["user"]["customer_profile_id"], profile.pk)
        self.assertEqual(again.data["data"]["user"]["onboarding_step"], "ready")
