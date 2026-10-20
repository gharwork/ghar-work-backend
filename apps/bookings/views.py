from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.bookings.serializers import (
    BookingSerializer,
    CustomerCancelBookingSerializer,
    ResolveCancelRequestSerializer,
    WorkerCancelBookingSerializer,
)
from apps.bookings.services.booking_service import BookingService
from apps.common.api_response_builder import ApiResponse
from apps.common.constants import RoleEnum
from apps.common.custom_pagination import StandardResultsPagination
from apps.common.exceptions import ForbiddenDomainError
from apps.common.permissions import IsWorker


class BookingListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        status_filter = request.query_params.get("status")
        bookings = BookingService.list_user_bookings(request.user, status=status_filter)
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(bookings, request)
        serializer = BookingSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class BookingDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, id):
        booking = BookingService.get_booking_for_user(request.user, id)
        return ApiResponse.success(data=BookingSerializer(booking).data)


class BookingAcceptView(APIView):
    permission_classes = [IsWorker]

    def post(self, request, id):
        booking = BookingService.accept_booking(request.user, id)
        return ApiResponse.success(
            message=f"Booking transitioned successfully to '{booking.status}'.",
            data=BookingSerializer(booking).data,
        )


class BookingDeclineView(APIView):
    permission_classes = [IsWorker]

    def post(self, request, id):
        booking = BookingService.decline_booking(request.user, id)
        return ApiResponse.success(
            message=f"Booking transitioned successfully to '{booking.status}'.",
            data=BookingSerializer(booking).data,
        )


class BookingCancelView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, id):
        if request.user.role and request.user.role.role_key == RoleEnum.CUSTOMER:
            serializer = CustomerCancelBookingSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            booking = BookingService.cancel_booking_by_customer(
                acting_user=request.user,
                booking_id=id,
                reopen_listing=serializer.validated_data["reopen_listing"],
                reason=serializer.validated_data.get("reason", ""),
            )
        elif request.user.role and request.user.role.role_key == RoleEnum.WORKER:
            serializer = WorkerCancelBookingSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            booking = BookingService.cancel_booking_by_worker(
                acting_user=request.user,
                booking_id=id,
                reason=serializer.validated_data["reason"],
            )
        else:
            raise ForbiddenDomainError("Only customers and workers can cancel bookings.")

        return ApiResponse.success(
            message=f"Booking transitioned successfully to '{booking.status}'.",
            data=BookingSerializer(booking).data,
        )


class BookingCancelRequestResolveView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, id):
        serializer = ResolveCancelRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data["decision"]

        booking = BookingService.resolve_cancel_request(
            acting_user=request.user,
            booking_id=id,
            decision=decision,
        )
        return ApiResponse.success(
            message=f"Booking transitioned successfully to '{booking.status}'.",
            data=BookingSerializer(booking).data,
        )


class BookingCompleteView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, id):
        booking = BookingService.complete_booking(request.user, id)
        return ApiResponse.success(
            message=f"Booking transitioned successfully to '{booking.status}'.",
            data=BookingSerializer(booking).data,
        )


class BookingAvailableActionsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, id):
        actions = BookingService.get_available_actions_for_user(request.user, id)
        return ApiResponse.success(data=actions)
