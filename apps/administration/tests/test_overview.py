from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.administration.models import AuditAction, AuditLog, AuditTarget
from apps.common.constants import BookingStatus, RoleEnum
from .base import BASE, AdminTestCase

User = get_user_model()


class DashboardStatsTests(AdminTestCase):
    def test_counts_reflect_records(self):
        self.make_booking()
        self.make_booking(BookingStatus.DONE)
        self.customer.is_active = False
        self.customer.save(update_fields=["is_active"])
        data = self.client.get(BASE + "stats/").data["data"]
        self.assertEqual(data["users"]["total"], 3)
        self.assertEqual((data["users"]["active"], data["users"]["inactive"]), (2, 1))
        self.assertEqual(data["users"]["by_role"], {"CUSTOMER": 1, "WORKER": 1, "ADMIN": 1, "UNASSIGNED": 0})
        self.assertEqual(data["workers"], {"total": 1, "verified": 0, "pending_verification": 1})
        self.assertEqual(data["job_listings"]["total"], 3)
        self.assertEqual(data["job_listings"]["by_status"]["ASSIGNED"], 2)
        self.assertEqual(data["bookings"]["open_cancel_requests"], 1)
        self.assertEqual(data["bookings"]["by_status"]["DONE"], 1)
        self.assertEqual(data["categories"], {"total": 1, "active": 1})
        self.assertEqual(data["recent_activity"], [])


class AuditTrailTests(AdminTestCase):
    def test_existing_admin_actions_are_audited(self):
        self.client.patch(
            f"/api/v1/users/{self.customer.pk}/", {"is_active": False, "reason": "Fraud report"}, format="json"
        )
        self.client.patch(
            f"/api/v1/profiles/workers/{self.worker_profile.pk}/", {"is_verified_worker": True}, format="json"
        )
        self.client.patch(
            f"/api/v1/profiles/customers/{self.customer_profile.pk}/", {"city": "Lahore", "latitude": 31, "longitude": 74}, format="json"
        )
        actions = list(AuditLog.objects.order_by("id").values_list("action", "note"))
        self.assertEqual(
            actions,
            [
                (AuditAction.USER_DEACTIVATED, "Fraud report"),
                (AuditAction.WORKER_VERIFIED, ""),
                (AuditAction.PROFILE_UPDATED, ""),
            ],
        )

    def test_owner_edits_are_not_audited(self):
        self.as_user(self.customer).patch(
            f"/api/v1/profiles/customers/{self.customer_profile.pk}/", {"city": "Lahore", "latitude": 31, "longitude": 74}, format="json"
        )
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_deleting_a_linked_profile_is_a_conflict(self):
        response = self.client.delete(f"/api/v1/profiles/customers/{self.customer_profile.pk}/")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_audit_list_filters_and_hides_ip(self):
        self.client.post(BASE + "categories/", {"service_name": "Painting"}, format="json", REMOTE_ADDR="10.1.2.3")
        self.client.post(
            f"{BASE}workers/{self.worker_profile.pk}/verification/", {"is_verified": True}, format="json"
        )
        self.assertEqual(AuditLog.objects.filter(ip_address="10.1.2.3").count(), 1)
        url = BASE + "audit-logs/"
        rows = self.client.get(url).data["data"]
        self.assertEqual([row["action"] for row in rows], [AuditAction.WORKER_VERIFIED, AuditAction.CATEGORY_CREATED])
        self.assertNotIn("ip_address", rows[0])
        self.assertEqual(rows[0]["actor_label"], "Ada Admin")
        by_action = self.client.get(url, {"action": "category_created"}).data
        self.assertEqual(by_action["pagination"]["count"], 1)
        by_target = self.client.get(url, {"target_type": AuditTarget.WORKER_PROFILE}).data
        self.assertEqual(by_target["pagination"]["count"], 1)
        self.assertEqual(self.client.get(url, {"search": "painting"}).data["pagination"]["count"], 1)
        self.assertEqual(self.client.get(BASE + "stats/").data["data"]["recent_activity"][0]["id"], rows[0]["id"])


class CreateAdminCommandTests(AdminTestCase):
    def run_command(self, **options):
        output = StringIO()
        call_command("create_admin", stdout=output, **options)
        return output.getvalue()

    def test_creates_admin_by_phone(self):
        self.admin.delete()
        self.run_command(phone="0300 1234567", first_name="Sana")
        user = User.objects.get(phone="+923001234567")
        self.assertEqual((user.role.role_key, user.first_name, user.is_active), (RoleEnum.ADMIN, "Sana", True))

    def test_requires_identity_and_valid_phone(self):
        with self.assertRaises(CommandError):
            self.run_command()
        with self.assertRaises(CommandError):
            self.run_command(phone="12")

    def test_promotion_needs_explicit_flag(self):
        self.admin.delete()
        with self.assertRaises(CommandError):
            self.run_command(phone=self.customer.phone)
        self.run_command(phone=self.customer.phone, promote=True)
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.role.role_key, RoleEnum.ADMIN)

    def test_is_idempotent_for_existing_admin(self):
        self.run_command(phone=self.admin.phone)
        self.assertEqual(User.objects.filter(role__role_key=RoleEnum.ADMIN).count(), 1)

    def test_refuses_a_second_administrator(self):
        with self.assertRaises(CommandError):
            self.run_command(phone="0300 1234567")
        with self.assertRaises(CommandError):
            self.run_command(phone=self.customer.phone, promote=True)
        self.assertEqual(User.objects.filter(role__role_key=RoleEnum.ADMIN).count(), 1)
