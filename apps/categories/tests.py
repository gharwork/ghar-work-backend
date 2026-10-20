from django.test import TestCase
from apps.categories.models import ServiceCategory
from apps.roles.models import Role


class ServiceCategoryKeyUppercaseTests(TestCase):
    def test_save_service_category_uppercases_key(self):
        cat = ServiceCategory.objects.create(
            service_name="Plumbing Services",
            service_key="plumber",
        )
        cat.refresh_from_db()
        self.assertEqual(cat.service_key, "PLUMBER")

    def test_save_role_uppercases_key(self):
        role = Role.objects.create(
            role_display_name="Worker Role",
            role_key="worker",
        )
        role.refresh_from_db()
        self.assertEqual(role.role_key, "WORKER")
