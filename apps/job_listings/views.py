from rest_framework import status
from rest_framework.views import APIView

from apps.bookings.serializers import BookingSerializer
from apps.common.api_response_builder import ApiResponse
from apps.common.custom_pagination import StandardResultsPagination
from apps.common.permissions import IsAdmin, IsCustomer, IsWorker
from apps.job_listings.serializers import (
    JobListingCreateSerializer,
    JobListingSerializer,
    JobListingUpdateSerializer,
    JobSubmissionCreateSerializer,
    JobSubmissionSerializer,
    MarketJobSerializer,
)
from apps.job_listings.services.listing_service import JobListingService
from apps.job_listings.services.marketplace_service import JobMarketService
from apps.job_listings.services.submission_service import JobSubmissionService


# ---------------------------------------------------------
# Customer Namespace Views (IsCustomer)
# ---------------------------------------------------------

class CustomerJobListingListCreateView(APIView):
    permission_classes = [IsCustomer]

    def post(self, request):
        serializer = JobListingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        listing = JobListingService.create_listing(request.user, serializer.validated_data)
        return ApiResponse.success(
            message="Job listing created successfully.",
            data=JobListingSerializer(listing).data,
            status_code=status.HTTP_201_CREATED,
        )

    def get(self, request):
        status_filter = request.query_params.get("status")
        listings = JobListingService.list_customer_listings(request.user, status=status_filter)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(listings, request)
        serializer = JobListingSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class CustomerJobListingDetailView(APIView):
    permission_classes = [IsCustomer]

    def get(self, request, id):
        listing = JobListingService.get_customer_listing(request.user, id)
        return ApiResponse.success(data=JobListingSerializer(listing).data)

    def patch(self, request, id):
        serializer = JobListingUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        listing = JobListingService.edit_listing(request.user, id, serializer.validated_data)
        return ApiResponse.success(
            message="Job listing updated successfully.",
            data=JobListingSerializer(listing).data,
        )


class CustomerJobListingCancelView(APIView):
    permission_classes = [IsCustomer]

    def post(self, request, id):
        listing = JobListingService.cancel_listing(request.user, id)
        return ApiResponse.success(
            message="Job listing cancelled successfully.",
            data=JobListingSerializer(listing).data,
        )


class CustomerJobListingRenewView(APIView):
    permission_classes = [IsCustomer]

    def post(self, request, id):
        listing = JobMarketService.renew(request.user, id)
        return ApiResponse.success(
            message="Job listing renewed.", data=JobListingSerializer(listing).data
        )


class CustomerJobListingProposalsView(APIView):
    permission_classes = [IsCustomer]

    def get(self, request, id):
        submissions = JobSubmissionService.list_submissions_for_listing(request.user, id)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(submissions, request)
        serializer = JobSubmissionSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class CustomerProposalApproveView(APIView):
    permission_classes = [IsCustomer]

    def post(self, request, id):
        booking = JobSubmissionService.approve_submission(request.user, id)
        return ApiResponse.success(
            message="Proposal approved and booking created.",
            data=BookingSerializer(booking).data,
            status_code=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------
# Worker Namespace Views (IsWorker)
# ---------------------------------------------------------

class WorkerJobListingListView(APIView):
    permission_classes = [IsWorker]

    def get(self, request):
        listings = JobMarketService.search(request.user, request.query_params)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(listings, request)
        return paginator.get_paginated_response(MarketJobSerializer(page, many=True).data)


class WorkerJobListingDetailView(APIView):
    permission_classes = [IsWorker]

    def get(self, request, id):
        listing = JobMarketService.detail(request.user, id)
        return ApiResponse.success(data=MarketJobSerializer(listing).data)


class WorkerJobListingSummaryView(APIView):
    permission_classes = [IsWorker]

    def get(self, request):
        count = JobMarketService.new_count(request.user, request.query_params.get("since"))
        return ApiResponse.success(data={"new_jobs": count})


class WorkerProposalSubmitView(APIView):
    permission_classes = [IsWorker]

    def post(self, request, id):
        serializer = JobSubmissionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        submission = JobSubmissionService.submit_proposal(
            request.user, id, serializer.validated_data
        )
        return ApiResponse.success(
            message="Proposal submitted successfully.",
            data=JobSubmissionSerializer(submission).data,
            status_code=status.HTTP_201_CREATED,
        )


class WorkerProposalListView(APIView):
    permission_classes = [IsWorker]

    def get(self, request):
        proposals = JobSubmissionService.list_worker_proposals(request.user)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(proposals, request)
        serializer = JobSubmissionSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class WorkerProposalWithdrawView(APIView):
    permission_classes = [IsWorker]

    def post(self, request, id):
        submission = JobSubmissionService.withdraw_proposal(request.user, id)
        return ApiResponse.success(
            message="Proposal withdrawn successfully.",
            data=JobSubmissionSerializer(submission).data,
        )


# ---------------------------------------------------------
# Admin Namespace Views (IsAdmin)
# ---------------------------------------------------------

class AdminJobListingListView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        status_filter = request.query_params.get("status")
        category_filter = request.query_params.get("category")

        listings = JobListingService.list_admin_job_listings(
            status=status_filter,
            category=category_filter,
        )
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(listings, request)
        serializer = JobListingSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)
