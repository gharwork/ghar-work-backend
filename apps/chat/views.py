from django.conf import settings
from django.db.models import Q
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import UserRateThrottle
from apps.bookings.models import Booking
from . import services
from .control import require


class ChatThrottle(UserRateThrottle):
    rate = "240/min"


class ChatView(APIView):
    throttle_classes = [ChatThrottle]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        require(settings.MUVLK_ENABLED and settings.MUVLK_APP_ID and (getattr(settings, "MUVLK_API_KEY", "") or settings.MUVLK_APPLICATION_SECRET), "chat_not_configured", 503)
        require(request.user.role and request.user.role.role_key in ("CUSTOMER", "WORKER"), "chat_forbidden", 403)
        require(len(request.body) <= 147456, "chat_request_size", 413)

    def result(self, data):
        response = Response({"success": True, "message": "", "data": data})
        response["Cache-Control"] = "no-store"
        return response


class Bootstrap(ChatView):
    def get(self, request):
        after = request.query_params.get("after", "0")
        require(after.isdigit())
        bookings = list(Booking.objects.select_related("customer_profile", "worker_profile", "job_listing__service_category")
                        .filter(Q(customer_profile__user=request.user) | Q(worker_profile__user=request.user))
                        .filter(status__in=services.READABLE, pk__gt=int(after)).order_by("pk")[:101])
        records = []
        for booking in bookings[:100]:
            peer = booking.worker_profile if booking.customer_profile.user_id == request.user.pk else booking.customer_profile
            records.append({"id": f"booking_{booking.pk}", "bookingId": booking.pk,
                            "peerParticipantId": services.participant(peer.user_id),
                            "name": f"{peer.first_name} {peer.last_name}", "job": booking.job_listing.title,
                            "service": booking.job_listing.service_category.service_name,
                            "price": str(booking.price_snapshot), "status": booking.status,
                            "canSend": booking.status in services.LIVE})
        return self.result({"appId": settings.MUVLK_APP_ID, "accountId": services.participant(request.user.pk),
                            "participantId": services.participant(request.user.pk), "signalingUrl": settings.MUVLK_SIGNALING_URL,
                            "iceServers": settings.MUVLK_ICE_SERVERS, "iceTransportPolicy": settings.MUVLK_ICE_POLICY,
                            "conversations": records, "next": bookings[99].pk if len(bookings) > 100 else None})


class Authorize(ChatView):
    def post(self, request, booking_id):
        return self.result(services.authorize(request.user, booking_id, request.data, request.headers.get("Origin")))


class Registry(ChatView):
    def get(self, request, booking_id, session_id):
        return self.result(services.fetch_session(request.user, booking_id, session_id))


class Challenge(ChatView):
    def post(self, request, booking_id):
        return self.result(services.challenge(request.user, booking_id, request.data, request.headers.get("Origin")))


class HistoryAuthorize(ChatView):
    def post(self, request, booking_id):
        return self.result(services.history_authorize(request.user, booking_id, request.data, request.headers.get("Origin")))


class History(ChatView):
    def post(self, request, booking_id, action):
        return self.result(services.storage(request.user, booking_id, action, request.data, request.headers.get("X-Muvlk-History"), request.headers.get("Origin")))
