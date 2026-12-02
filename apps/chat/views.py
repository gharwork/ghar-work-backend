from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle
from apps.bookings.serializers import BookingSerializer
from . import inbox, services, threads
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

    def ref(self):
        if "thread_id" in self.kwargs:
            return services.thread_ref(self.kwargs["thread_id"])
        return services.booking_ref(self.kwargs["booking_id"])


class Device(ChatView):
    def get(self, request):
        account = services.participant(request.user.pk)
        return self.result({"appId": settings.MUVLK_APP_ID, "accountId": account, "participantId": account, "registerDevice": True})

    def post(self, request):
        return self.result(services.register_inbox_device(request.user, request.data, request.headers.get("Origin")))


class Peer(ChatView):
    def post(self, request, session_id, **kwargs):
        return self.result(services.refresh_peer(request.user, self.ref(), session_id, request.headers.get("Origin")))


class Bootstrap(ChatView):
    def get(self, request):
        after = request.query_params.get("after", "0")
        require(after.isdigit())
        records, following = inbox.conversations(request.user, int(after))
        return self.result({"appId": settings.MUVLK_APP_ID, "accountId": services.participant(request.user.pk),
                            "participantId": services.participant(request.user.pk), "signalingUrl": settings.MUVLK_SIGNALING_URL,
                            "iceServers": settings.MUVLK_ICE_SERVERS, "iceTransportPolicy": settings.MUVLK_ICE_POLICY,
                            "conversations": records, "next": following, "registerDevice": True})


class Authorize(ChatView):
    def post(self, request, **kwargs):
        return self.result(services.authorize(request.user, self.ref(), request.data, request.headers.get("Origin")))


class Registry(ChatView):
    def get(self, request, session_id, **kwargs):
        return self.result(services.fetch_session(request.user, self.ref(), session_id))


class Challenge(ChatView):
    def post(self, request, **kwargs):
        return self.result(services.challenge(request.user, self.ref(), request.data, request.headers.get("Origin")))


class HistoryAuthorize(ChatView):
    def post(self, request, **kwargs):
        return self.result(services.history_authorize(request.user, self.ref(), request.data, request.headers.get("Origin")))


class History(ChatView):
    def post(self, request, action, **kwargs):
        return self.result(services.storage(request.user, self.ref(), action, request.data, request.headers.get("X-Muvlk-History"), request.headers.get("Origin")))


class ThreadStart(ChatView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "chat_start"

    def post(self, request):
        thread = threads.start(request.user, request.data)
        return self.result(inbox.single_thread(thread, request.user))


class ThreadDetail(ChatView):
    def get(self, request, thread_id):
        thread = services.membership(request.user, self.ref()).conversation
        return self.result(inbox.single_thread(thread, request.user))


class ThreadBlock(ChatView):
    def post(self, request, thread_id):
        require(isinstance(request.data, dict) and set(request.data) == {"blocked"})
        thread = threads.set_blocked(request.user, thread_id, request.data["blocked"])
        return self.result(inbox.single_thread(thread, request.user))


class ThreadReport(ChatView):
    def post(self, request, thread_id):
        thread = threads.report(request.user, thread_id, request.data)
        return self.result(inbox.single_thread(thread, request.user))


class ThreadHire(ChatView):
    def post(self, request, thread_id):
        booking = threads.hire(request.user, thread_id, request.data)
        return self.result(BookingSerializer(booking).data)
