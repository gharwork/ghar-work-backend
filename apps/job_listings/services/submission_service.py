from django.db import transaction

from apps.bookings.services.booking_service import BookingService
from apps.common.constants import JobListingStatus, JobSubmissionStatus
from apps.common.exceptions import (
    ConflictDomainError,
    ForbiddenDomainError,
    NotFoundDomainError,
)
from apps.job_listings.models import JobListing, JobSubmission
from apps.profiles.models import WorkerProfile


class JobSubmissionService:
    @classmethod
    @transaction.atomic
    def submit_proposal(cls, worker_user, listing_id, data):
        try:
            worker_profile = (
                WorkerProfile.objects.select_for_update()
                .prefetch_related("categories")
                .get(user=worker_user)
            )
        except WorkerProfile.DoesNotExist:
            raise ForbiddenDomainError("Only users with a Worker Profile can submit proposals.")

        if not worker_profile.is_verified_worker:
            raise ForbiddenDomainError("Admin approval is required to submit a proposal.")

        try:
            listing = JobListing.objects.select_for_update().get(id=listing_id)
        except JobListing.DoesNotExist:
            raise NotFoundDomainError("Job listing not found.")

        if listing.status != JobListingStatus.OPEN:
            raise ConflictDomainError(
                f"Proposals can only be submitted to OPEN listings. Current status: '{listing.status}'."
            )

        # Worker must offer this category
        if not worker_profile.categories.filter(id=listing.service_category_id, is_active=True).exists():
            raise ForbiddenDomainError(
                "You do not offer services in the category required for this job listing."
            )

        # One submission per worker per listing
        if JobSubmission.objects.filter(job_listing=listing, worker_profile=worker_profile).exists():
            raise ConflictDomainError("You have already submitted a proposal for this job listing.")

        submission = JobSubmission.objects.create(
            job_listing=listing,
            worker_profile=worker_profile,
            quoted_price=data["quoted_price"],
            message=data.get("message", ""),
            status=JobSubmissionStatus.PENDING,
        )

        return submission

    @classmethod
    @transaction.atomic
    def withdraw_proposal(cls, worker_user, submission_id):
        try:
            submission = JobSubmission.objects.select_for_update().get(id=submission_id)
        except JobSubmission.DoesNotExist:
            raise NotFoundDomainError("Job submission not found.")

        listing = JobListing.objects.select_for_update().get(id=submission.job_listing_id)

        if submission.worker_profile.user_id != worker_user.id:
            raise NotFoundDomainError("Job submission not found.")

        if listing.status != JobListingStatus.OPEN:
            raise ConflictDomainError(
                f"Proposals can only be withdrawn while the job listing is OPEN. Current status: '{listing.status}'."
            )

        if submission.status != JobSubmissionStatus.PENDING:
            raise ConflictDomainError(
                f"Only PENDING proposals can be withdrawn. Current status: '{submission.status}'."
            )

        submission.status = JobSubmissionStatus.WITHDRAWN
        submission.save(update_fields=["status"])
        return submission

    @staticmethod
    def list_submissions_for_listing(customer_user, listing_id):
        from apps.job_listings.services.listing_service import JobListingService
        listing = JobListingService.get_customer_listing(customer_user, listing_id)

        return (
            JobSubmission.objects.filter(job_listing=listing)
            .select_related("worker_profile", "worker_profile__user")
            .order_by("-created_at")
        )

    @staticmethod
    def list_worker_proposals(worker_user):
        try:
            worker_profile = WorkerProfile.objects.get(user=worker_user)
        except WorkerProfile.DoesNotExist:
            raise ForbiddenDomainError("Only users with a Worker Profile can view proposals.")

        return (
            JobSubmission.objects.filter(worker_profile=worker_profile)
            .select_related("job_listing", "job_listing__customer_profile", "job_listing__service_category")
            .order_by("-created_at")
        )

    @classmethod
    def approve_submission(cls, customer_user, submission_id):
        return BookingService.create_booking_from_approval(customer_user, submission_id)
