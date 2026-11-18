from apps.administration.models import AuditLog
from .base import BASE, AdminTestCase

READ_ROUTES = ["stats/", "audit-logs/", "categories/", "bookings/", "job-listings/"]


class AdminAccessTests(AdminTestCase):
    def test_anonymous_requests_are_rejected(self):
        self.client.force_authenticate(None)
        for route in READ_ROUTES:
            self.assertEqual(self.client.get(BASE + route).status_code, 401, route)

    def test_customers_and_workers_are_forbidden(self):
        for user in (self.customer, self.worker):
            client = self.as_user(user)
            for route in READ_ROUTES:
                self.assertEqual(client.get(BASE + route).status_code, 403, route)

    def test_non_admins_cannot_mutate(self):
        client = self.as_user(self.worker)
        attempts = [
            ("post", "categories/", {"service_name": "Painting"}),
            ("patch", f"categories/{self.category.pk}/", {"is_active": False}),
            ("post", f"job-listings/{self.listing.pk}/cancel/", {"reason": "Spam listing"}),
            ("post", f"workers/{self.worker_profile.pk}/verification/", {"is_verified": True}),
        ]
        for method, route, body in attempts:
            response = getattr(client, method)(BASE + route, body, format="json")
            self.assertEqual(response.status_code, 403, route)
        self.worker_profile.refresh_from_db()
        self.assertFalse(self.worker_profile.is_verified_worker)
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_deactivated_admin_loses_access(self):
        self.admin.is_active = False
        self.admin.save(update_fields=["is_active"])
        self.client.force_authenticate(None)
        from rest_framework_simplejwt.tokens import RefreshToken

        token = RefreshToken.for_user(self.admin).access_token
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(self.client.get(BASE + "stats/").status_code, 401)

    def test_admin_can_read_every_section(self):
        for route in READ_ROUTES:
            response = self.client.get(BASE + route)
            self.assertEqual(response.status_code, 200, route)
            self.assertTrue(response.data["success"])
