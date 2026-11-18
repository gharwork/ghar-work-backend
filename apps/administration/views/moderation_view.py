from apps.bookings.serializers import BookingSerializer
from apps.common.api_response_builder import ApiResponse
from apps.job_listings.serializers import JobListingSerializer
from apps.profiles.serializers import WorkerProfileSerializer
from ..models import AuditAction, AuditTarget
from ..serializers import ReasonSerializer, ResolveCancelSerializer, WorkerVerificationSerializer
from ..services import AuditService, ModerationService
from .base import AdminAPIView


class AdminBookingListView(AdminAPIView):
    def get(self, request):
        bookings = ModerationService.list_bookings(
            status=request.query_params.get("status"),
            search=request.query_params.get("search"),
        )
        return self.paginated(request, bookings, BookingSerializer)


class AdminBookingResolveView(AdminAPIView):
    def post(self, request, id):
        serializer = ResolveCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data["decision"]
        booking = ModerationService.resolve_cancel_request(request.user, id, decision)
        approved = decision == "APPROVE"
        AuditService.record(
            request,
            AuditAction.CANCEL_REQUEST_APPROVED if approved else AuditAction.CANCEL_REQUEST_REJECTED,
            AuditTarget.BOOKING,
            booking,
            target_label=f"Booking #{booking.pk}",
            note=serializer.validated_data.get("note", ""),
            metadata={"status": booking.status},
        )
        return ApiResponse.success(
            message="Cancellation approved." if approved else "Cancellation rejected; booking resumed.",
            data=BookingSerializer(booking).data,
        )


class AdminJobListingListView(AdminAPIView):
    def get(self, request):
        listings = ModerationService.list_listings(
            status=request.query_params.get("status"),
            category=request.query_params.get("category"),
            search=request.query_params.get("search"),
        )
        return self.paginated(request, listings, JobListingSerializer)


class AdminJobListingCancelView(AdminAPIView):
    def post(self, request, id):
        serializer = ReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        listing = ModerationService.cancel_listing(id)
        AuditService.record(
            request,
            AuditAction.JOB_CANCELLED,
            AuditTarget.JOB_LISTING,
            listing,
            target_label=listing.title,
            note=serializer.validated_data["reason"],
        )
        return ApiResponse.success(
            message="Job listing removed.", data=JobListingSerializer(listing).data
        )


class AdminWorkerVerificationView(AdminAPIView):
    def post(self, request, id):
        serializer = WorkerVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        is_verified = serializer.validated_data["is_verified"]
        profile = ModerationService.set_worker_verification(id, is_verified)
        AuditService.record(
            request,
            AuditAction.WORKER_VERIFIED if is_verified else AuditAction.WORKER_UNVERIFIED,
            AuditTarget.WORKER_PROFILE,
            profile,
            note=serializer.validated_data.get("note", ""),
        )
        return ApiResponse.success(
            message="Worker verified." if is_verified else "Worker verification removed.",
            data=WorkerProfileSerializer(profile).data,
        )
