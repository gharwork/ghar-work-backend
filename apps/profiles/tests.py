from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from apps.categories.models import ServiceCategory
from apps.roles.models import Role
from apps.common.constants import RoleEnum
from apps.profiles.models import CustomerProfile, WorkerProfile

User = get_user_model()


class ProfileTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.customer_role = Role.objects.create(role_key=RoleEnum.CUSTOMER, role_display_name="Customer")
        self.worker_role = Role.objects.create(role_key=RoleEnum.WORKER, role_display_name="Worker")
        self.admin_role = Role.objects.create(role_key=RoleEnum.ADMIN, role_display_name="Admin")
        self.category = ServiceCategory.objects.create(service_name="Plumbing", service_key="plumbing")

        self.customer_user = User.objects.create_user(
            phone="+923001234560",
            first_name="Ali",
            last_name="Khan",
            role=self.customer_role,
        )
        self.customer_user_2 = User.objects.create_user(
            phone="+923001234562",
            first_name="Bilal",
            last_name="Ahmed",
            role=self.customer_role,
        )
        self.worker_user = User.objects.create_user(
            phone="+923001234561",
            first_name="Ahmed",
            last_name="Raza",
            role=self.worker_role,
        )
        self.admin_user = User.objects.create_user(
            email="admin@gharwork.com",
            role=self.admin_role,
        )

    def test_customer_profile_creation_and_columns(self):
        self.client.force_authenticate(user=self.customer_user)
        response = self.client.post(
            "/api/v1/profiles/customers/",
            {
                "formatted_address": "House 1, Street 2, Lahore",
                "latitude": 31.5204,
                "longitude": 74.3587,
                "place_id": "ChIJb_TestPlaceId",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["success"])

        profile = CustomerProfile.objects.get(user=self.customer_user)
        self.assertEqual(profile.first_name, "Ali")
        self.assertEqual(profile.last_name, "Khan")
        self.assertEqual(profile.jobs_posted, 0)
        self.assertEqual(profile.jobs_completed, 0)
        self.assertEqual(profile.jobs_cancelled, 0)
        self.assertEqual(profile.place_id, "ChIJb_TestPlaceId")

    def test_worker_profile_creation_and_columns(self):
        self.client.force_authenticate(user=self.worker_user)
        response = self.client.post(
            "/api/v1/profiles/workers/",
            {
                "cnic_number": "35201-9876543-1",
                "bio": "Experienced plumber with 5 years experience.",
                "years_experience": 5,
                "starting_price": "1500.00",
                "formatted_address": "Workshop 5, Lahore",
                "latitude": 31.5204,
                "longitude": 74.3587,
                "place_id": "ChIJb_WorkerPlaceId",
                "categories": [self.category.id],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["success"])

        profile = WorkerProfile.objects.get(user=self.worker_user)
        self.assertEqual(profile.first_name, "Ahmed")
        self.assertEqual(profile.cnic_number, "35201-9876543-1")
        self.assertFalse(profile.is_verified_worker)
        self.assertEqual(profile.jobs_completed, 0)
        self.assertEqual(profile.jobs_cancelled, 0)
        self.assertTrue(profile.categories.filter(id=self.category.id).exists())

    def test_missing_names_on_profile_creation_return_400(self):
        # User without names on User model
        user_no_name = User.objects.create_user(phone="+923009999991", role=self.customer_role)
        self.client.force_authenticate(user=user_no_name)
        response = self.client.post("/api/v1/profiles/customers/", {"formatted_address": "Lahore"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])
        self.assertIn("first_name", response.data["data"])
        self.assertIn("last_name", response.data["data"])

    def test_customer_calling_get_customers_gets_403(self):
        self.client.force_authenticate(user=self.customer_user)
        response = self.client.get("/api/v1/profiles/customers/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(response.data["success"])

    def test_customer_requesting_another_customer_profile_gets_404(self):
        profile_2 = CustomerProfile.objects.create(
            user=self.customer_user_2,
            first_name="Bilal",
            last_name="Ahmed",
        )
        self.client.force_authenticate(user=self.customer_user)
        response = self.client.get(f"/api/v1/profiles/customers/{profile_2.id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(response.data["success"])

    def test_worker_sending_is_verified_worker_gets_403(self):
        worker_profile = WorkerProfile.objects.create(
            user=self.worker_user,
            first_name="Ahmed",
            last_name="Raza",
            cnic_number="35201-1111111-9",
        )
        self.client.force_authenticate(user=self.worker_user)
        response = self.client.patch(
            f"/api/v1/profiles/workers/{worker_profile.id}/",
            {"is_verified_worker": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(response.data["success"])
        self.assertEqual(response.data["message"], "Only admins can change verification status.")

    def test_admin_updates_worker_verification(self):
        worker_profile = WorkerProfile.objects.create(
            user=self.worker_user,
            first_name="Ahmed",
            last_name="Raza",
            cnic_number="35201-1111111-8",
        )
        self.client.force_authenticate(user=self.admin_user)
        response = self.client.patch(
            f"/api/v1/profiles/workers/{worker_profile.id}/",
            {"is_verified_worker": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        worker_profile.refresh_from_db()
        self.assertTrue(worker_profile.is_verified_worker)

    def test_public_worker_profile_rules(self):
        worker_profile = WorkerProfile.objects.create(
            user=self.worker_user,
            first_name="Ahmed",
            last_name="Raza",
            cnic_number="35201-1111111-7",
            is_verified_worker=False,
        )
        # Unverified worker requested by stranger -> 404
        response = self.client.get(f"/api/v1/profiles/workers/{worker_profile.id}/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        # Verified worker requested by stranger -> public fields only
        worker_profile.is_verified_worker = True
        worker_profile.save()
        response2 = self.client.get(f"/api/v1/profiles/workers/{worker_profile.id}/")
        self.assertEqual(response2.status_code, status.HTTP_200_OK)
        self.assertNotIn("cnic_number", response2.data["data"])

        # Owner gets all fields even if unverified
        worker_profile.is_verified_worker = False
        worker_profile.save()
        self.client.force_authenticate(user=self.worker_user)
        response3 = self.client.get(f"/api/v1/profiles/workers/{worker_profile.id}/")
        self.assertEqual(response3.status_code, status.HTTP_200_OK)
        self.assertIn("cnic_number", response3.data["data"])

    def test_nearby_workers_search(self):
        electric_cat = ServiceCategory.objects.create(service_name="Electrician", service_key="ELECTRICIAN")

        # Worker 1: ~0.5 km away, Plumbing, verified
        w1_user = User.objects.create_user(phone="+923000000001", role=self.worker_role)
        w1 = WorkerProfile.objects.create(
            user=w1_user,
            first_name="Nearby",
            last_name="Worker",
            cnic_number="35201-0000001-1",
            latitude=31.5250,
            longitude=74.3600,
            is_verified_worker=True,
        )
        w1.categories.set([self.category])

        # Worker 2: ~2.5 km away, Electrician, verified
        w2_user = User.objects.create_user(phone="+923000000002", role=self.worker_role)
        w2 = WorkerProfile.objects.create(
            user=w2_user,
            first_name="Further",
            last_name="Electrician",
            cnic_number="35201-0000002-2",
            latitude=31.5400,
            longitude=74.3700,
            is_verified_worker=True,
        )
        w2.categories.set([electric_cat])

        # Worker 3: ~20 km away, Plumbing, verified (outside 5km)
        w3_user = User.objects.create_user(phone="+923000000003", role=self.worker_role)
        w3 = WorkerProfile.objects.create(
            user=w3_user,
            first_name="Far",
            last_name="Worker",
            cnic_number="35201-0000003-3",
            latitude=31.7000,
            longitude=74.5000,
            is_verified_worker=True,
        )
        w3.categories.set([self.category])

        # Worker 4: ~0.2 km away, Plumbing, UNVERIFIED (must be excluded)
        w4_user = User.objects.create_user(phone="+923000000004", role=self.worker_role)
        w4 = WorkerProfile.objects.create(
            user=w4_user,
            first_name="Unverified",
            last_name="Worker",
            cnic_number="35201-0000004-4",
            latitude=31.5210,
            longitude=74.3590,
            is_verified_worker=False,
        )
        w4.categories.set([self.category])

        # 1. Search without lat/lon -> 400
        res = self.client.get("/api/v1/profiles/workers/nearby/")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        # 2. Search within 5km from (31.5204, 74.3587)
        res = self.client.get("/api/v1/profiles/workers/nearby/?latitude=31.5204&longitude=74.3587&radius_km=5")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        results = res.data["data"]
        self.assertEqual(len(results), 2)  # w1 and w2
        self.assertEqual(results[0]["id"], w1.id)
        self.assertEqual(results[1]["id"], w2.id)
        self.assertTrue(results[0]["distance_km"] <= results[1]["distance_km"])
        self.assertNotIn("cnic_number", results[0])

        # 3. Filter by category "PLUMBING"
        res_cat = self.client.get("/api/v1/profiles/workers/nearby/?latitude=31.5204&longitude=74.3587&category=PLUMBING")
        self.assertEqual(res_cat.status_code, status.HTTP_200_OK)
        results_cat = res_cat.data["data"]
        self.assertEqual(len(results_cat), 1)
        self.assertEqual(results_cat[0]["id"], w1.id)

        # 4. Authenticated customer uses customer's profile lat/lon automatically
        CustomerProfile.objects.create(
            user=self.customer_user,
            first_name="Ali",
            last_name="Khan",
            latitude=31.5204,
            longitude=74.3587,
        )
        self.client.force_authenticate(user=self.customer_user)
        res_cust = self.client.get("/api/v1/profiles/workers/nearby/?radius_km=5")
        self.assertEqual(res_cust.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res_cust.data["data"]), 2)
