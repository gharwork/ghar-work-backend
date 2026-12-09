from apps.administration.models import AuditAction, AuditLog, SiteTheme
from apps.categories.models import ServiceCategory
from .base import BASE, AdminTestCase

URL = BASE + "categories/"


class CategoryAdminTests(AdminTestCase):
    def test_list_includes_inactive_categories_and_usage(self):
        ServiceCategory.objects.create(service_name="Painting", service_key="PAINTING", is_active=False)
        response = self.client.get(URL)
        rows = {row["service_key"]: row for row in response.data["data"]}
        self.assertEqual(set(rows), {"PLUMBING", "PAINTING"})
        self.assertEqual(rows["PLUMBING"]["worker_count"], 1)
        self.assertEqual(rows["PLUMBING"]["listing_count"], 1)
        self.assertFalse(rows["PAINTING"]["is_active"])

    def test_filters_by_status_and_search(self):
        ServiceCategory.objects.create(service_name="Painting", service_key="PAINTING", is_active=False)
        inactive = self.client.get(URL, {"is_active": "false"}).data["data"]
        self.assertEqual([row["service_key"] for row in inactive], ["PAINTING"])
        found = self.client.get(URL, {"search": "plum"}).data["data"]
        self.assertEqual([row["service_key"] for row in found], ["PLUMBING"])

    def test_create_derives_key_and_writes_audit(self):
        response = self.client.post(URL, {"service_name": "  AC Repair & Service "}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["data"]["service_key"], "AC_REPAIR_SERVICE")
        self.assertEqual(response.data["data"]["service_name"], "AC Repair & Service")
        log = AuditLog.objects.get()
        self.assertEqual(log.action, AuditAction.CATEGORY_CREATED)
        self.assertEqual(log.actor, self.admin)

    def test_create_rejects_duplicates_and_invalid_input(self):
        duplicate = self.client.post(URL, {"service_name": "plumbing"}, format="json")
        self.assertEqual(duplicate.status_code, 409)
        same_key = self.client.post(
            URL, {"service_name": "Pipes", "service_key": "plumbing"}, format="json"
        )
        self.assertEqual(same_key.status_code, 409)
        for body in ({}, {"service_name": "A"}, {"service_name": "Tiles", "service_key": "bad key!"}):
            self.assertEqual(self.client.post(URL, body, format="json").status_code, 400, body)
        self.assertEqual(self.client.post(URL, {"service_name": "!!!"}, format="json").status_code, 400)
        self.assertEqual(ServiceCategory.objects.count(), 1)

    def test_category_image_is_visible_and_can_be_replaced_or_cleared(self):
        plumbing_image = "https://example.com/plumbing.webp"
        SiteTheme.objects.create(pk=1, appearance={"shadow": "flat", "category_images": {"PLUMBING": plumbing_image}})
        image_url = "https://example.com/fan.webp"
        created = self.client.post(URL, {"service_name": "Fan Repair", "image_url": image_url}, format="json")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["data"]["image_url"], image_url)
        category_url = f'{URL}{created.data["data"]["id"]}/'
        rows = self.client.get(URL).data["data"]
        self.assertEqual({row["service_key"]: row["image_url"] for row in rows}, {"FAN_REPAIR": image_url, "PLUMBING": plumbing_image})

        replacement = "/home-repair.webp"
        self.assertEqual(self.client.patch(category_url, {"image_url": replacement}, format="json").status_code, 200)
        public_theme = "/api/v1/site/theme/"
        appearance = self.client.get(public_theme).data["data"]["appearance"]
        self.assertEqual(appearance, {"shadow": "flat", "category_images": {"PLUMBING": plumbing_image, "FAN_REPAIR": replacement}})
        self.assertEqual(self.client.patch(category_url, {"image_url": ""}, format="json").data["data"]["image_url"], "")
        self.assertEqual(self.client.get(public_theme).data["data"]["appearance"]["category_images"], {"PLUMBING": plumbing_image})

    def test_invalid_category_image_leaves_the_category_unchanged(self):
        response = self.client.patch(
            f"{URL}{self.category.pk}/", {"service_name": "Pipes", "image_url": "file:///tmp/private"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.category.refresh_from_db()
        self.assertEqual(self.category.service_name, "Plumbing")
        self.assertFalse(SiteTheme.objects.exists())

    def test_update_renames_and_deactivates(self):
        response = self.client.patch(
            f"{URL}{self.category.pk}/", {"service_name": "Plumber", "is_active": False}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.category.refresh_from_db()
        self.assertEqual((self.category.service_name, self.category.is_active), ("Plumber", False))
        self.assertEqual(self.category.service_key, "PLUMBING")
        log = AuditLog.objects.get()
        self.assertEqual(log.metadata["is_active"], {"from": True, "to": False})
        public = self.client.get("/api/v1/categories/").data
        self.assertEqual(public["data"] if isinstance(public, dict) else public, [])

    def test_update_without_change_writes_no_audit(self):
        response = self.client.patch(f"{URL}{self.category.pk}/", {"is_active": True}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_update_validation_and_missing_record(self):
        other = ServiceCategory.objects.create(service_name="Painting", service_key="PAINTING")
        clash = self.client.patch(f"{URL}{other.pk}/", {"service_name": "PLUMBING"}, format="json")
        self.assertEqual(clash.status_code, 409)
        self.assertEqual(self.client.patch(f"{URL}{other.pk}/", {}, format="json").status_code, 400)
        missing = self.client.patch(f"{URL}999999/", {"is_active": False}, format="json")
        self.assertEqual(missing.status_code, 404)
