from django.test import TestCase
from rest_framework.test import APIClient

from apps.common import testing


class PublicationTests(TestCase):
    def setUp(self):
        self.customer = testing.customer(can_post_jobs=True)
        self.worker = testing.worker()
        self.category = testing.category()
        self.worker.worker_profile.categories.add(self.category)
        self.admin = testing.User.objects.create_user(email="admin@example.invalid", role=testing.role("ADMIN"))
        self.client = APIClient()

    def as_user(self, user):
        self.client.force_authenticate(user)
        return self.client

    def decide(self, user, url, record, decision):
        return self.as_user(user).post(url, {"updated_at": record["updated_at"], "decision": decision})

    def test_job_must_be_reviewed_after_edits(self):
        jobs = "/api/v1/customer/job-listings/"
        market = "/api/v1/worker/job-listings/"
        job = self.as_user(self.customer).post(jobs, {"service_category": self.category.pk,
                                                    "title": "Repair tap"}).data["data"]
        review = f"/api/v1/admin/job-listings/{job['id']}/review/"
        self.assertEqual(self.as_user(self.worker).get(market).data["data"], [])
        self.assertEqual(self.decide(self.customer, review, job, "APPROVE").status_code, 403)
        self.assertEqual(self.decide(self.admin, review, job, "DECLINE").data["data"]["status"], "DECLINED")
        edited = self.as_user(self.customer).patch(f"{jobs}{job['id']}/", {"title": "Fix water leak"}).data["data"]
        self.assertEqual(edited["status"], "PENDING_REVIEW")
        self.assertEqual(self.decide(self.admin, review, job, "APPROVE").status_code, 409)
        self.assertEqual(self.decide(self.admin, review, edited, "APPROVE").status_code, 200)
        self.assertEqual(self.as_user(self.worker).get(market).data["data"][0]["title"], "Fix water leak")

    def test_only_approved_services_of_verified_workers_and_active_categories_are_public(self):
        services = "/api/v1/profiles/worker-services/"
        directory = "/api/v1/directory/workers/"
        service = self.as_user(self.worker).post(services, {"category": self.category.pk, "price": 1000}, format="json").data["data"]
        review = f"/api/v1/admin/worker-services/{service['id']}/review/"
        self.assertEqual(self.as_user(self.customer).get(directory).data["data"], [])
        self.assertEqual(self.decide(self.worker, review, service, "APPROVE").status_code, 403)
        self.assertEqual(self.decide(self.admin, review, service, "APPROVE").status_code, 200)
        self.assertEqual(len(self.as_user(self.customer).get(directory).data["data"]), 1)
        self.category.is_active = False
        self.category.save()
        self.assertEqual(self.client.get(directory).data["data"], [])
        self.category.is_active = True
        self.category.save()
        profile = self.worker.worker_profile
        profile.is_verified_worker = False
        profile.save()
        self.assertEqual(self.client.get(directory).data["data"], [])
