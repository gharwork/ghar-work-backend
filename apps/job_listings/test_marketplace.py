from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.common import testing
from apps.job_listings.models import JobListing

JOBS = "/api/v1/worker/job-listings/"


def post_job(customer_user, category, title, budget=None, location=testing.LAHORE, **fields):
    fields.setdefault("status", "OPEN")
    profile = customer_user.customer_profile
    return JobListing.objects.create(
        customer_profile=profile, service_category=category, title=title, budget=budget,
        formatted_address=profile.formatted_address, latitude=location[0], longitude=location[1],
        **fields,
    )


class JobMarketTests(TestCase):
    def setUp(self):
        self.plumbing = testing.category("Plumbing")
        self.cleaning = testing.category("Cleaning")
        self.customer = testing.customer(can_post_jobs=True)
        self.remote = testing.customer("Sana", city="Karachi", location=testing.KARACHI)
        self.worker = testing.worker()
        testing.offer(self.worker, self.plumbing)
        self.leak = post_job(self.customer, self.plumbing, "Fix kitchen leak", budget=3000)
        self.clean = post_job(self.customer, self.cleaning, "Deep clean flat", budget=8000)
        self.far = post_job(self.remote, self.plumbing, "Replace tap", location=testing.KARACHI)
        self.client = APIClient()
        self.client.force_authenticate(self.worker)

    def titles(self, **params):
        response = self.client.get(JOBS, params)
        self.assertEqual(response.status_code, 200, response.content)
        return {item["title"] for item in response.json()["data"]}

    def test_worker_sees_open_jobs_in_own_categories(self):
        self.assertEqual(self.titles(), {"Fix kitchen leak", "Replace tap"})
        self.assertEqual(self.titles(category="cleaning"), set())
        self.assertEqual(self.titles(mine="true"), {"Fix kitchen leak", "Replace tap"})
        self.assertEqual(self.titles(city="Karachi"), {"Replace tap"})
        self.assertEqual(self.titles(min_budget=5000), set())
        self.assertEqual(self.titles(search="leak"), {"Fix kitchen leak"})
        self.assertEqual(self.titles(radius_km=30), {"Fix kitchen leak"})

    def test_sorting(self):
        testing.offer(self.worker, self.cleaning)
        ordered = [j["title"] for j in self.client.get(JOBS, {"sort": "budget_high"}).json()["data"]]
        self.assertEqual(ordered[:2], ["Deep clean flat", "Fix kitchen leak"])
        nearest = self.client.get(JOBS, {"sort": "nearest"}).json()["data"]
        self.assertEqual(nearest[-1]["title"], "Replace tap")
        self.assertEqual(self.client.get(JOBS, {"sort": "oldest"}).status_code, 400)

    def test_closed_expired_direct_and_inactive_customer_jobs_are_hidden(self):
        JobListing.objects.filter(pk=self.leak.pk).update(status="ASSIGNED")
        JobListing.objects.filter(pk=self.clean.pk).update(updated_at=timezone.now() - timedelta(days=15))
        post_job(self.customer, self.plumbing, "Direct hire", is_direct=True, status="OPEN")
        self.remote.is_active = False
        self.remote.save()
        self.assertEqual(self.titles(), set())
        self.assertEqual(self.client.get(f"{JOBS}{self.leak.pk}/").status_code, 404)

    def test_detail_hides_customer_private_data(self):
        job = self.client.get(f"{JOBS}{self.leak.pk}/").json()["data"]
        self.assertEqual(job["customer"]["first_name"], "Ayesha")
        self.assertEqual(job["distance_km"], 0.0)
        self.assertNotIn(self.customer.phone, str(job))
        self.assertNotIn("customer_profile", job)

    def test_new_job_badge_counts_only_offered_categories(self):
        summary = f"{JOBS}summary/"
        self.assertEqual(self.client.get(summary).json()["data"]["new_jobs"], 2)
        later = (timezone.now() + timedelta(minutes=1)).isoformat()
        self.assertEqual(self.client.get(summary, {"since": later}).json()["data"]["new_jobs"], 0)
        self.assertEqual(self.client.get(summary, {"since": "yesterday"}).status_code, 400)

    def test_customers_cannot_browse_the_job_market(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get(JOBS).status_code, 403)

    def test_customer_renews_expired_job(self):
        JobListing.objects.filter(pk=self.leak.pk).update(updated_at=timezone.now() - timedelta(days=20))
        self.client.force_authenticate(self.customer)
        mine = self.client.get("/api/v1/customer/job-listings/").json()["data"]
        self.assertTrue(next(j for j in mine if j["id"] == self.leak.pk)["is_expired"])
        renewed = self.client.post(f"/api/v1/customer/job-listings/{self.leak.pk}/renew/")
        self.assertEqual(renewed.status_code, 200)
        self.assertFalse(renewed.json()["data"]["is_expired"])
        self.client.force_authenticate(self.remote)
        self.assertEqual(self.client.post(f"/api/v1/customer/job-listings/{self.leak.pk}/renew/").status_code, 404)
