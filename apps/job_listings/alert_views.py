import base64
import re
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.views import APIView

from apps.common.api_response_builder import ApiResponse
from apps.common.custom_pagination import StandardResultsPagination
from apps.common.exceptions import ConflictDomainError, ValidationDomainError
from apps.common.permissions import IsCustomer, IsWorker
from .models import PushDevice
from .services.alerts import visible_alerts
from .services.push import configured


class WorkerAlerts(APIView):
    permission_classes = [IsWorker]

    def get(self, request):
        rows = visible_alerts(request.user).order_by("-id")
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(rows, request)
        response = paginator.get_paginated_response([{
            "id": item.pk, "job": item.job_id, "title": item.job.title,
            "category": item.job.service_category.service_name, "distance_km": item.distance_km,
            "read": item.read, "created_at": item.created_at,
            **({"worker_profile": item.service.worker_profile_id,
                "worker_name": f"{item.service.worker_profile.first_name} {item.service.worker_profile.last_name}".strip()}
               if item.service_id else {}),
        } for item in page])
        response.data.update(unread=rows.filter(read=False).count(),
                             push_key=settings.WEB_PUSH_PUBLIC_KEY if configured() else "")
        return response


class CustomerAlerts(WorkerAlerts):
    permission_classes = [IsCustomer]


class ReadWorkerAlert(APIView):
    permission_classes = [IsWorker]

    def post(self, request, id):
        item = get_object_or_404(visible_alerts(request.user), pk=id)
        if not item.read:
            item.read = True
            item.save(update_fields=["read"])
        return ApiResponse.success(data={"read": True})


class ReadCustomerAlert(ReadWorkerAlert):
    permission_classes = [IsCustomer]


class PushSubscription(serializers.Serializer):
    endpoint = serializers.URLField(max_length=2048)
    p256dh = serializers.CharField(max_length=90)
    auth = serializers.CharField(max_length=24)

    def validate_endpoint(self, value):
        url = urlsplit(value)
        # Limit delivery to browser push gateways. Workers supply this URL.
        host = url.hostname or ""
        allowed = (host in ("fcm.googleapis.com", "updates.push.services.mozilla.com",
                            "web.push.apple.com", "push.services.mozilla.com")
                   or host.endswith((".notify.windows.com", ".push.apple.com")))
        if url.scheme != "https" or url.netloc != host or not allowed or not url.path.strip("/") or url.fragment:
            raise serializers.ValidationError("This browser push service is unsupported.")
        return value

    def validate(self, attrs):
        try:
            def key(name):
                value = attrs[name]
                if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
                    raise ValueError
                return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
            point = key("p256dh")
            if len(key("auth")) != 16 or len(point) != 65:
                raise ValueError
            ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
        except ValueError:
            raise serializers.ValidationError("Please enable notifications in this browser again.")
        return attrs


class WorkerPushDevice(APIView):
    permission_classes = [IsWorker]

    @transaction.atomic
    def put(self, request):
        if not configured():
            raise ConflictDomainError("Device notifications are currently unavailable.")
        form = PushSubscription(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        user = get_user_model().objects.select_for_update().get(pk=request.user.pk)
        existing = user.job_push_devices.filter(endpoint=data["endpoint"]).exists()
        if not existing and user.job_push_devices.count() >= 12:
            raise ValidationDomainError("Remove an old device before adding another.")
        device, _ = PushDevice.objects.get_or_create(endpoint=data["endpoint"], defaults={
            "user": user, "p256dh": data["p256dh"], "auth": data["auth"]})
        if device.user_id != user.pk or device.p256dh != data["p256dh"] or device.auth != data["auth"]:
            raise ConflictDomainError("Turn device notifications off, then enable them again.")
        return ApiResponse.success(data={"enabled": True})

    def delete(self, request):
        PushDevice.objects.filter(user=request.user, endpoint=request.data.get("endpoint", "")).delete()
        return ApiResponse.success(data={"enabled": False})


class CustomerPushDevice(WorkerPushDevice):
    permission_classes = [IsCustomer]
