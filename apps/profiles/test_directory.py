from django.test import TestCase
from rest_framework.test import APIClient

from apps.common import testing
from apps.profiles.models import ContactReveal, WorkerService

SERVICES = "/api/v1/profiles/worker-services/"
WORKERS = "/api/v1/directory/workers/"


class WorkerCatalogTests(TestCase):
    def setUp(self):
        self.plumbing = testing.category("Plumbing")
        self.cleaning = testing.category("Cleaning")
        self.worker = testing.worker()
        self.client = APIClient()
        self.client.force_authenticate(self.worker)

    def add(self, category, price="1500"):
        return self.client.post(SERVICES, {"category": category.pk, "price": price}, format="json")

    def test_worker_adds_lists_and_summary_follows(self):
        self.assertEqual(self.add(self.plumbing, "2000").status_code, 201)
        self.assertEqual(self.add(self.cleaning, "900").status_code, 201)
        listed = self.client.get(SERVICES).json()["data"]
        self.assertEqual({item["category"]["service_key"] for item in listed}, {"PLUMBING", "CLEANING"})
        profile = self.worker.worker_profile
        profile.refresh_from_db()
        self.assertEqual(profile.starting_price, 900)
        self.assertEqual(profile.categories.count(), 2)

    def test_one_service_per_category_and_valid_price(self):
        self.assertEqual(self.add(self.plumbing).status_code, 201)
        self.assertEqual(self.add(self.plumbing).status_code, 409)
        self.assertEqual(self.add(self.cleaning, "0").status_code, 400)
        self.assertEqual(self.add(self.cleaning, "abc").status_code, 400)

    def test_update_pause_and_delete(self):
        service_id = self.add(self.plumbing).json()["data"]["id"]
        url = f"{SERVICES}{service_id}/"
        response = self.client.patch(url, {"price": "2500", "is_active": False}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["data"]["is_active"])
        self.assertEqual(self.worker.worker_profile.categories.count(), 0)
        changed = self.client.patch(url, {"category": self.cleaning.pk}, format="json")
        self.assertEqual(changed.status_code, 400)
        self.assertEqual(self.client.delete(url).status_code, 200)
        self.assertFalse(WorkerService.objects.exists())

    def test_other_workers_and_customers_cannot_touch_services(self):
        service_id = self.add(self.plumbing).json()["data"]["id"]
        self.client.force_authenticate(testing.worker("Other"))
        self.assertEqual(self.client.patch(f"{SERVICES}{service_id}/", {"price": "1"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(f"{SERVICES}{service_id}/").status_code, 404)
        self.client.force_authenticate(testing.customer())
        self.assertEqual(self.client.get(SERVICES).status_code, 403)

    def test_profile_setup_creates_first_service(self):
        newcomer = testing.User.objects.create_user(
            phone="+923450000001", first_name="New", last_name="Worker", role=testing.role("WORKER")
        )
        self.client.force_authenticate(newcomer)
        response = self.client.post(
            "/api/v1/profiles/workers/",
            {"cnic_number": "35202-9999999-9", "starting_price": "1800", "years_experience": 4,
             "latitude": 31, "longitude": 74, "categories": [self.plumbing.pk]},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertFalse(WorkerService.objects.filter(worker_profile__user=newcomer).exists())
        from apps.profiles.services.worker_service import WorkerProfileService
        WorkerProfileService.admin_update_worker_verification_by_id(newcomer.worker_profile.pk, True)
        service = WorkerService.objects.get(worker_profile__user=newcomer)
        self.assertEqual(service.review_status, WorkerService.Review.PENDING)
        self.assertEqual((service.category, service.price, service.years_experience), (self.plumbing, 1800, 4))


class DirectoryTests(TestCase):
    def setUp(self):
        self.plumbing = testing.category("Plumbing")
        self.cleaning = testing.category("Cleaning")
        self.near = testing.worker("Near")
        self.far = testing.worker("Far", city="Karachi", location=testing.KARACHI)
        testing.offer(self.near, self.plumbing, price=2000, years_experience=2)
        testing.offer(self.far, self.plumbing, price=1000, years_experience=9)
        testing.offer(self.near, self.cleaning, price=700)
        self.customer = testing.customer()
        self.client = APIClient()
        self.client.force_authenticate(self.customer)

    def names(self, **params):
        response = self.client.get(WORKERS, params)
        self.assertEqual(response.status_code, 200, response.content)
        return [item["worker"]["first_name"] for item in response.json()["data"]]

    def test_requires_sign_in(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(WORKERS).status_code, 401)

    def test_category_city_price_and_verified_filters(self):
        self.assertEqual(self.names(category="plumbing"), ["Far", "Near"])
        self.assertEqual(self.names(category=self.cleaning.pk), ["Near"])
        self.assertEqual(self.names(category="PLUMBING", city="karachi"), ["Far"])
        self.assertEqual(self.names(category="PLUMBING", max_price=1500), ["Far"])
        self.assertEqual(self.names(category="PLUMBING", min_price=1500), ["Near"])
        self.assertEqual(self.names(category="PLUMBING", verified="true"), ["Far", "Near"])

    def test_distance_filter_and_sorting(self):
        here = {"latitude": testing.LAHORE[0], "longitude": testing.LAHORE[1], "category": "PLUMBING"}
        self.assertEqual(self.names(**here, radius_km=25), ["Near"])
        self.assertEqual(self.names(**here, sort="price_low"), ["Far", "Near"])
        self.assertEqual(self.names(**here, sort="experience"), ["Far", "Near"])
        cards = self.client.get(WORKERS, {**here, "sort": "nearest"}).json()["data"]
        self.assertEqual(cards[0]["distance_km"], 0.0)
        self.assertGreater(cards[1]["distance_km"], 900)

    def test_invalid_filters_are_rejected(self):
        for params in ({"sort": "random"}, {"min_price": "x"}, {"min_price": 5, "max_price": 1},
                       {"latitude": 200, "longitude": 10}, {"latitude": 31, "longitude": 74, "radius_km": 0}):
            self.assertEqual(self.client.get(WORKERS, params).status_code, 400, params)

    def test_paused_services_and_inactive_workers_are_hidden(self):
        WorkerService.objects.filter(worker_profile__user=self.near, category=self.plumbing).update(is_active=False)
        self.far.is_active = False
        self.far.save()
        self.assertEqual(self.names(category="PLUMBING"), [])
        counts = {c["service_key"]: c["worker_count"] for c in self.client.get("/api/v1/directory/categories/").json()["data"]}
        self.assertEqual(counts, {"PLUMBING": 0, "CLEANING": 1})

    def test_public_profile_never_contains_private_fields(self):
        profile = self.client.get(f"{WORKERS}{self.near.worker_profile.pk}/").json()["data"]
        self.assertEqual(len(profile["services"]), 2)
        self.assertTrue(profile["phone_available"])
        for private in ("cnic_number", "phone", "latitude", "address_line", "formatted_address"):
            self.assertNotIn(private, profile)
        self.assertNotIn("+92", str(self.client.get(WORKERS).json()))

    def test_contact_reveal_is_logged_and_customer_only(self):
        url = f"{WORKERS}{self.near.worker_profile.pk}/contact/"
        self.assertEqual(self.client.post(url).json()["data"]["phone"], self.near.phone)
        self.client.post(url)
        self.assertEqual(ContactReveal.objects.count(), 1)
        self.client.force_authenticate(self.far)
        self.assertEqual(self.client.post(url).status_code, 403)

    def test_worker_can_hide_phone(self):
        profile = self.near.worker_profile
        profile.show_phone = False
        profile.save()
        self.assertEqual(self.client.post(f"{WORKERS}{profile.pk}/contact/").status_code, 404)
        self.assertFalse(self.client.get(f"{WORKERS}{profile.pk}/").json()["data"]["phone_available"])
