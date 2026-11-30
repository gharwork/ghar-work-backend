from django.db import transaction
from django.utils import timezone

from apps.bookings.models import Booking, BookingLocation, BookingStatusEvent
from apps.bookings.state_machine import get_available_actions, get_transition_rule
from apps.common.constants import (
    BookingStatus,
    CompletedBy,
    JobListingStatus,
    JobSubmissionStatus,
    RoleEnum,
)
from apps.common.exceptions import (
    ConflictDomainError,
    ForbiddenDomainError,
    NotFoundDomainError,
    ValidationDomainError,
)
from apps.job_listings.models import JobListing, JobSubmission
from apps.profiles.models import CustomerProfile, WorkerProfile


class BookingService:
    @staticmethod
    def get_actor_role(user, booking=None):
        if not user or not user.is_authenticated:
            return None
        if user.role and user.role.role_key == RoleEnum.ADMIN:
            return RoleEnum.ADMIN
        if booking:
            if booking.customer_profile.user_id == user.id:
                return RoleEnum.CUSTOMER
            if booking.worker_profile.user_id == user.id:
                return RoleEnum.WORKER
        elif user.role:
            return user.role.role_key
        return None

    @classmethod
    @transaction.atomic
    def create_booking_from_approval(cls, customer_user, submission_id):
        try:
            submission = JobSubmission.objects.select_for_update().get(id=submission_id)
        except JobSubmission.DoesNotExist:
            raise NotFoundDomainError("Job submission not found.")

        try:
            listing = JobListing.objects.select_for_update().get(id=submission.job_listing_id)
        except JobListing.DoesNotExist:
            raise NotFoundDomainError("Job listing not found.")

        if listing.customer_profile.user_id != customer_user.id:
            raise NotFoundDomainError("Job listing not found.")

        if listing.status != JobListingStatus.OPEN:
            raise ConflictDomainError(
                f"Cannot approve submission: listing status is '{listing.status}', expected 'OPEN'."
            )

        if submission.status != JobSubmissionStatus.PENDING:
            raise ConflictDomainError(
                f"Cannot approve submission: submission status is '{submission.status}', expected 'PENDING'."
            )

        active_booking_exists = Booking.objects.filter(
            job_listing=listing,
            status__in=[
                BookingStatus.PENDING_CONFIRMATION,
                BookingStatus.IN_PROGRESS,
                BookingStatus.CANCEL_REQUESTED,
            ],
        ).exists()
        if active_booking_exists:
            raise ConflictDomainError("An active booking already exists for this job listing.")

        if not WorkerProfile.objects.filter(pk=submission.worker_profile_id, is_verified_worker=True,
                                            user__is_active=True, categories=listing.service_category,
                                            categories__is_active=True).exists():
            raise ConflictDomainError("The worker is no longer eligible for this job.")

        # Update submission to ACCEPTED
        submission.status = JobSubmissionStatus.ACCEPTED
        submission.save(update_fields=["status"])

        # Create booking in PENDING_CONFIRMATION
        booking = Booking.objects.create(
            job_listing=listing,
            customer_profile=listing.customer_profile,
            worker_profile=submission.worker_profile,
            job_submission=submission,
            price_snapshot=submission.quoted_price,
            formatted_address=listing.formatted_address,
            latitude=listing.latitude,
            longitude=listing.longitude,
            place_id=listing.place_id,
            status=BookingStatus.PENDING_CONFIRMATION,
        )

        # Update listing to ASSIGNED
        listing.status = JobListingStatus.ASSIGNED
        listing.save(update_fields=["status", "updated_at"])

        # Write initial status event
        BookingStatusEvent.objects.create(
            booking=booking,
            from_status=None,
            to_status=BookingStatus.PENDING_CONFIRMATION,
            user=customer_user,
            note="Booking created via submission approval",
        )

        return booking

    @classmethod
    @transaction.atomic
    def transition_booking(cls, acting_user, booking_id, action, note=""):
        try:
            booking = Booking.objects.select_for_update().get(id=booking_id)
        except Booking.DoesNotExist:
            raise NotFoundDomainError("Booking not found.")

        listing = JobListing.objects.select_for_update().get(id=booking.job_listing_id)
        actor_role = cls.get_actor_role(acting_user, booking)

        if not actor_role:
            raise ForbiddenDomainError("You do not have permission to act on this booking.")

        rule = get_transition_rule(booking.status, action, actor_role)

        from_status = booking.status
        to_status = rule.to_status

        # Update booking timestamps & fields
        booking.status = to_status
        if from_status == BookingStatus.IN_PROGRESS:
            BookingLocation.objects.filter(booking=booking).delete()

        if rule.set_confirmed_at:
            booking.confirmed_at = timezone.now()

        if rule.set_cancel_requested_at:
            booking.cancel_requested_at = timezone.now()

        if rule.clear_cancel_requested_at:
            booking.cancel_requested_at = None

        if rule.set_completed_at:
            booking.completed_at = timezone.now()
            booking.completed_by = (
                CompletedBy.CUSTOMER if actor_role == RoleEnum.CUSTOMER else CompletedBy.WORKER
            )

        booking.save()

        # Update listing status
        listing.status = rule.listing_after
        listing.save(update_fields=["status", "updated_at"])

        # When a listing becomes CLOSED or CANCELLED, reject remaining PENDING submissions
        if rule.listing_after in (JobListingStatus.CLOSED, JobListingStatus.CANCELLED):
            JobSubmission.objects.filter(
                job_listing=listing, status=JobSubmissionStatus.PENDING
            ).update(status=JobSubmissionStatus.REJECTED)

        # Counter updates with select_for_update()
        if rule.customer_cancelled_delta > 0:
            customer_profile = CustomerProfile.objects.select_for_update().get(id=booking.customer_profile_id)
            customer_profile.jobs_cancelled += rule.customer_cancelled_delta
            customer_profile.save(update_fields=["jobs_cancelled", "updated_at"])

        if rule.worker_cancelled_delta > 0:
            worker_profile = WorkerProfile.objects.select_for_update().get(id=booking.worker_profile_id)
            worker_profile.jobs_cancelled += rule.worker_cancelled_delta
            worker_profile.save(update_fields=["jobs_cancelled", "updated_at"])

        if rule.completed_delta > 0:
            customer_profile = CustomerProfile.objects.select_for_update().get(id=booking.customer_profile_id)
            customer_profile.jobs_completed += rule.completed_delta
            customer_profile.save(update_fields=["jobs_completed", "updated_at"])

            worker_profile = WorkerProfile.objects.select_for_update().get(id=booking.worker_profile_id)
            worker_profile.jobs_completed += rule.completed_delta
            worker_profile.save(update_fields=["jobs_completed", "updated_at"])

        # Record BookingStatusEvent in the same transaction
        BookingStatusEvent.objects.create(
            booking=booking,
            from_status=from_status,
            to_status=to_status,
            user=acting_user,
            note=note or f"Action: {action}",
        )

        return booking

    @classmethod
    def accept_booking(cls, acting_user, booking_id):
        return cls.transition_booking(
            acting_user=acting_user,
            booking_id=booking_id,
            action="worker_confirm",
            note="Worker accepted booking",
        )

    @classmethod
    def decline_booking(cls, acting_user, booking_id):
        return cls.transition_booking(
            acting_user=acting_user,
            booking_id=booking_id,
            action="worker_decline",
            note="Worker declined booking",
        )

    @classmethod
    def cancel_booking_by_customer(cls, acting_user, booking_id, reopen_listing: bool, reason: str = ""):
        action = "customer_drop_worker" if reopen_listing else "customer_cancel_job"
        return cls.transition_booking(
            acting_user=acting_user,
            booking_id=booking_id,
            action=action,
            note=reason or ("Customer dropped worker" if reopen_listing else "Customer cancelled job"),
        )

    @classmethod
    def cancel_booking_by_worker(cls, acting_user, booking_id, reason: str):
        if not reason or not reason.strip():
            raise ValidationDomainError("Reason is required to request cancellation.")
        return cls.transition_booking(
            acting_user=acting_user,
            booking_id=booking_id,
            action="worker_request_cancel",
            note=reason,
        )

    @classmethod
    def resolve_cancel_request(cls, acting_user, booking_id, decision: str):
        decision_upper = str(decision).strip().upper()
        if decision_upper not in ("APPROVE", "REJECT"):
            raise ValidationDomainError("Decision must be either APPROVE or REJECT.")

        try:
            booking = Booking.objects.get(id=booking_id)
        except Booking.DoesNotExist:
            raise NotFoundDomainError("Booking not found.")

        actor_role = cls.get_actor_role(acting_user, booking)
        if actor_role == RoleEnum.CUSTOMER:
            action = "customer_confirm_cancel" if decision_upper == "APPROVE" else "customer_reject_cancel"
        elif actor_role == RoleEnum.ADMIN:
            action = "admin_confirm_cancel" if decision_upper == "APPROVE" else "admin_reject_cancel"
        else:
            raise ForbiddenDomainError("Only the booking's customer or an admin can resolve cancel requests.")

        return cls.transition_booking(
            acting_user=acting_user,
            booking_id=booking_id,
            action=action,
            note=f"Cancel request resolved: {decision_upper}",
        )

    @classmethod
    def complete_booking(cls, acting_user, booking_id):
        return cls.transition_booking(
            acting_user=acting_user,
            booking_id=booking_id,
            action="mark_done",
            note="Booking marked as completed",
        )

    @classmethod
    @transaction.atomic
    def cancel_active_booking_for_listing(cls, customer_user, listing, note=""):
        active_booking = (
            Booking.objects.select_for_update()
            .filter(
                job_listing=listing,
                status__in=[
                    BookingStatus.PENDING_CONFIRMATION,
                    BookingStatus.IN_PROGRESS,
                    BookingStatus.CANCEL_REQUESTED,
                ],
            )
            .first()
        )
        if not active_booking:
            return None

        if active_booking.status in (BookingStatus.PENDING_CONFIRMATION, BookingStatus.IN_PROGRESS):
            return cls.transition_booking(
                acting_user=customer_user,
                booking_id=active_booking.id,
                action="customer_cancel_job",
                note=note or "Customer cancelled job listing",
            )
        elif active_booking.status == BookingStatus.CANCEL_REQUESTED:
            from_status = active_booking.status
            active_booking.status = BookingStatus.CANCELLED
            active_booking.save(update_fields=["status", "updated_at"])

            listing.status = JobListingStatus.CANCELLED
            listing.save(update_fields=["status", "updated_at"])

            # Worker jobs_cancelled increments because the request was the worker's
            worker_profile = WorkerProfile.objects.select_for_update().get(id=active_booking.worker_profile_id)
            worker_profile.jobs_cancelled += 1
            worker_profile.save(update_fields=["jobs_cancelled", "updated_at"])

            # Customer jobs_cancelled increments because the customer cancelled the job listing
            customer_profile = CustomerProfile.objects.select_for_update().get(id=listing.customer_profile_id)
            customer_profile.jobs_cancelled += 1
            customer_profile.save(update_fields=["jobs_cancelled", "updated_at"])

            # Reject remaining pending proposals
            JobSubmission.objects.filter(
                job_listing=listing, status=JobSubmissionStatus.PENDING
            ).update(status=JobSubmissionStatus.REJECTED)

            # Record BookingStatusEvent
            BookingStatusEvent.objects.create(
                booking=active_booking,
                from_status=from_status,
                to_status=BookingStatus.CANCELLED,
                user=customer_user,
                note=note or "Customer cancelled job listing with active cancel request",
            )
            return active_booking

    @classmethod
    def get_booking_for_user(cls, user, booking_id):
        try:
            booking = (
                Booking.objects.select_related(
                    "job_listing", "customer_profile", "worker_profile", "job_submission"
                )
                .prefetch_related("status_events")
                .get(id=booking_id)
            )
        except Booking.DoesNotExist:
            raise NotFoundDomainError("Booking not found.")

        is_admin = bool(user.role and user.role.role_key == RoleEnum.ADMIN)
        is_customer = bool(booking.customer_profile.user_id == user.id)
        is_worker = bool(booking.worker_profile.user_id == user.id)

        if not (is_admin or is_customer or is_worker):
            raise NotFoundDomainError("Booking not found.")
        return booking

    @classmethod
    def get_booking_by_id(cls, booking_id):
        try:
            return (
                Booking.objects.select_related(
                    "job_listing", "customer_profile", "worker_profile", "job_submission"
                )
                .prefetch_related("status_events")
                .get(id=booking_id)
            )
        except Booking.DoesNotExist:
            raise NotFoundDomainError("Booking not found.")

    @classmethod
    def get_available_actions_for_user(cls, user, booking_id):
        booking = cls.get_booking_for_user(user, booking_id)
        actor_role = cls.get_actor_role(user, booking)
        return get_available_actions(booking.status, actor_role)

    @staticmethod
    def list_user_bookings(user, status=None):
        queryset = Booking.objects.select_related(
            "job_listing", "customer_profile", "worker_profile"
        ).order_by("-created_at")

        if user.role and user.role.role_key == RoleEnum.CUSTOMER:
            queryset = queryset.filter(customer_profile__user=user)
        elif user.role and user.role.role_key == RoleEnum.WORKER:
            queryset = queryset.filter(worker_profile__user=user)
        elif user.role and user.role.role_key == RoleEnum.ADMIN:
            pass  # Admin sees all
        else:
            queryset = queryset.none()

        if status:
            status = str(status).strip().upper()
            queryset = queryset.filter(status=status)

        return queryset
