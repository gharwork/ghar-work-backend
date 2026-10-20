from django.utils import timezone
from rest_framework import serializers

from apps.bookings.models import Booking, BookingStatusEvent
from apps.common.constants import BookingStatus
from apps.profiles.serializers import CustomerProfileSerializer, WorkerProfileSerializer


class BookingStatusEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = BookingStatusEvent
        fields = [
            "id",
            "from_status",
            "to_status",
            "user",
            "note",
            "created_at",
        ]
        read_only_fields = fields


class BookingSerializer(serializers.ModelSerializer):
    customer_profile = CustomerProfileSerializer(read_only=True)
    worker_profile = WorkerProfileSerializer(read_only=True)
    status_events = BookingStatusEventSerializer(many=True, read_only=True)
    waiting_hours = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            "id",
            "job_listing_id",
            "customer_profile",
            "worker_profile",
            "job_submission_id",
            "price_snapshot",
            "formatted_address",
            "latitude",
            "longitude",
            "place_id",
            "status",
            "confirmed_at",
            "cancel_requested_at",
            "completed_at",
            "completed_by",
            "waiting_hours",
            "status_events",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_waiting_hours(self, obj):
        if obj.status == BookingStatus.CANCEL_REQUESTED and obj.cancel_requested_at:
            delta = timezone.now() - obj.cancel_requested_at
            return round(delta.total_seconds() / 3600.0, 2)
        return None


class CustomerCancelBookingSerializer(serializers.Serializer):
    reopen_listing = serializers.BooleanField(required=True)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class WorkerCancelBookingSerializer(serializers.Serializer):
    reason = serializers.CharField(required=True, allow_blank=False)


class ResolveCancelRequestSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["APPROVE", "REJECT", "approve", "reject"])
