from datetime import timedelta
import math
import uuid

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.common.api_response_builder import ApiResponse
from apps.common.exceptions import ConflictDomainError
from apps.common.utils.geo import haversine_distance
from .models import Booking, BookingLocation


class Position(serializers.Serializer):
    session = serializers.UUIDField()
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
    accuracy = serializers.FloatField(min_value=0, max_value=100000)
    observed_at = serializers.DateTimeField()

    def validate(self, attrs):
        now = timezone.now()
        if (not all(math.isfinite(attrs[k]) for k in ("latitude", "longitude", "accuracy")) or
                not now - timedelta(minutes=2) <= attrs["observed_at"] <= now + timedelta(seconds=10)):
            raise serializers.ValidationError("Waiting for a fresh location.")
        return attrs


class BookingLocationView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, id):
        booking = get_object_or_404(Booking.objects.filter(
            Q(customer_profile__user=request.user) | Q(worker_profile__user=request.user)), pk=id)
        point = BookingLocation.objects.filter(booking=booking, observed_at__gte=timezone.now() - timedelta(minutes=2)).first()
        data = None
        if booking.status == "IN_PROGRESS" and point:
            distance = haversine_distance(point.latitude, point.longitude, booking.latitude, booking.longitude)
            data = {"latitude": point.latitude, "longitude": point.longitude, "accuracy": point.accuracy,
                    "updated_at": point.observed_at, "distance_km": round(distance, 2) if distance is not None else None}
        response = ApiResponse.success(data=data)
        response["Cache-Control"] = "private, no-store"
        return response

    def active_booking(self, request, id):
        return get_object_or_404(Booking.objects.select_for_update(), pk=id,
                                 worker_profile__user=request.user, status="IN_PROGRESS")

    @transaction.atomic
    def post(self, request, id):
        booking = self.active_booking(request, id)
        point, _ = BookingLocation.objects.update_or_create(booking=booking, defaults={
            "session": uuid.uuid4(), "latitude": None, "longitude": None, "accuracy": None, "observed_at": None})
        return ApiResponse.success(data={"session": str(point.session)})

    @transaction.atomic
    def put(self, request, id):
        booking = self.active_booking(request, id)
        form = Position(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        point = BookingLocation.objects.filter(booking=booking, session=data.pop("session")).first()
        if not point:
            raise ConflictDomainError("Location sharing has stopped.")
        if not point.observed_at or data["observed_at"] > point.observed_at:
            BookingLocation.objects.filter(pk=point.pk).update(**data)
        return ApiResponse.success(data={"shared": True})

    @transaction.atomic
    def delete(self, request, id):
        booking = get_object_or_404(Booking.objects.select_for_update(), pk=id, worker_profile__user=request.user)
        session = serializers.UUIDField().run_validation(request.data.get("session"))
        BookingLocation.objects.filter(booking=booking, session=session).delete()
        return ApiResponse.success(data={"shared": False})
