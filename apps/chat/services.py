import base64
import hashlib
import json
import re
import secrets
import time
from collections import namedtuple
from datetime import datetime, timezone as dt_timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import Q, Sum
from apps.bookings.models import Booking
from .control import control, require, ChatError
from .models import Conversation, Enrollment, InboxDevice, Session, DeviceAccess, Ciphertext

# Accepted customer/provider conversations stay available for follow-up work.
LIVE = ("IN_PROGRESS", "CANCEL_REQUESTED", "DONE")
READABLE = (*LIVE, "DONE", "CANCELLED")
DEVICE_FIELDS = {"participantId", "deviceId", "origin", "authenticationPublicKey", "encryptionPublicKey"}
ENVELOPE_FIELDS = {"version", "purpose", "algorithm", "appId", "conversationId", "sessionId", "id", "sender", "recipient", "target", "copy", "createdAt", "liveExpiresAt", "retainUntil", "nonce", "ciphertext"}


def now():
    return int(time.time() * 1000)


def participant(user_id):
    return f"gw_{user_id}"


def exact(value, fields):
    require(isinstance(value, dict) and set(value) == set(fields))


def ident(value, length=64):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1," + str(length) + "}", value))


def decode(value, length=None):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]+", value))
    try:
        result = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except ValueError:
        raise ChatError("chat_encoding") from None
    require(base64.urlsafe_b64encode(result).decode().rstrip("=") == value and (length is None or len(result) == length))
    return result


Ref = namedtuple("Ref", "kind pk")
Scope = namedtuple("Scope", "ref booking conversation")


def booking_ref(booking_id):
    return Ref("booking", booking_id)


def thread_ref(thread_id):
    return Ref("direct", thread_id)


def lookup(ref, prefix):
    if ref.kind == "booking":
        return {f"{prefix}__booking_id": ref.pk}
    return {f"{prefix}__pk": ref.pk, f"{prefix}__booking__isnull": True}


def is_live(conversation):
    if conversation.booking_id:
        return conversation.booking.status in LIVE
    return conversation.blocked_by_id is None


def membership(user, ref, live=False, lock=False):
    require(user.is_active and user.role and user.role.role_key in ("CUSTOMER", "WORKER"), "chat_forbidden", 403)
    if ref.kind == "direct":
        return direct_membership(user, ref, live, lock)
    query = Booking.objects.select_related("customer_profile__user", "worker_profile__user", "job_listing__service_category")
    if lock:
        query = query.select_for_update(of=("self",))
    booking = query.filter(pk=ref.pk).filter(Q(customer_profile__user=user) | Q(worker_profile__user=user)).first()
    require(booking is not None, "chat_not_found", 404)
    require(booking.customer_profile.user.is_active and booking.worker_profile.user.is_active, "chat_member_inactive", 403)
    require(booking.status in (LIVE if live else READABLE), "chat_booking_not_active", 403)
    return Scope(ref, booking, None)


def direct_membership(user, ref, live, lock):
    query = Conversation.objects.select_related("customer", "worker")
    if lock:
        query = query.select_for_update(of=("self",))
    conversation = query.filter(pk=ref.pk, booking__isnull=True).filter(Q(customer=user) | Q(worker=user)).first()
    require(conversation is not None, "chat_not_found", 404)
    require(conversation.customer.is_active and conversation.worker.is_active, "chat_member_inactive", 403)
    require(not live or conversation.blocked_by_id is None, "chat_blocked", 403)
    return Scope(ref, None, conversation)


def conversation_for(scope):
    if scope.conversation is not None:
        return scope.conversation
    return Conversation.objects.get_or_create(booking=scope.booking)[0]


def scope_for(conversation, enrollment):
    return {"version": 1, "appId": settings.MUVLK_APP_ID, "accountId": participant(enrollment.user_id),
            "conversationId": conversation.public_id, "deviceId": enrollment.device_id}


def enrollment_checked(user, body, request_origin):
    exact(body, DEVICE_FIELDS)
    require(body["participantId"] == participant(user.pk), "chat_identity", 403)
    ident(body["deviceId"])
    require(body["origin"] == request_origin and request_origin in settings.MUVLK_ALLOWED_ORIGINS, "chat_origin", 403)
    for field in ("authenticationPublicKey", "encryptionPublicKey"):
        require(any(decode(body[field], 32)))


def remember_snapshot(conversation, snapshot):
    require(snapshot.get("appId") == settings.MUVLK_APP_ID and isinstance(snapshot.get("devices"), list), "chat_registry", 502)
    decode(snapshot.get("sessionId"), 32)
    Session.objects.update_or_create(id=snapshot["sessionId"], defaults={"conversation": conversation, "snapshot": snapshot})


def register_inbox_device(user, body, request_origin):
    exact(body, {"device", "signature"})
    device = body["device"]
    enrollment_checked(user, device, request_origin)
    proof = ["gharwork-inbox-v1", settings.MUVLK_APP_ID, device["participantId"], device["deviceId"],
             request_origin, device["authenticationPublicKey"], device["encryptionPublicKey"]]
    try:
        Ed25519PublicKey.from_public_bytes(decode(device["authenticationPublicKey"], 32)).verify(
            decode(body["signature"], 64), json.dumps(proof, separators=(",", ":"), ensure_ascii=False).encode())
    except InvalidSignature:
        raise ChatError("chat_device_proof", 403) from None
    default, _ = InboxDevice.objects.get_or_create(user=user, app_id=settings.MUVLK_APP_ID, origin=request_origin,
                                                   defaults={"device": device})
    return {"default": default.device == device}


def enroll_offline_peer(scope, conversation, user, request_origin, snapshot):
    if scope.booking:
        members = (scope.booking.customer_profile.user_id, scope.booking.worker_profile.user_id)
    else:
        members = (conversation.customer_id, conversation.worker_id)
    peer_id = members[1] if user.pk == members[0] else members[0]
    if any(d["participantId"] == participant(peer_id) for d in snapshot["devices"]):
        return False
    enrollment = Enrollment.objects.filter(conversation=conversation, user_id=peer_id).first()
    if enrollment is None:
        default = InboxDevice.objects.filter(user_id=peer_id, app_id=settings.MUVLK_APP_ID, origin=request_origin).first()
        if default is None:
            return False
        enrollment = Enrollment.objects.create(conversation=conversation, user_id=peer_id,
                                               device_id=default.device["deviceId"], device=default.device)
    if enrollment.revoked:
        return False
    control(f'/sessions/{snapshot["sessionId"]}/participants', "POST", {**enrollment.device, "ttlSeconds": 600})
    return True


@transaction.atomic
def authorize(user, ref, body, request_origin):
    scope = membership(user, ref, live=True, lock=True)
    enrollment_checked(user, body, request_origin)
    conversation = conversation_for(scope)
    enrolled = Enrollment.objects.filter(conversation=conversation, user=user).first()
    if enrolled:
        require(not enrolled.revoked and enrolled.device == body, "chat_device_reenrollment_required", 409)
    else:
        enrolled = Enrollment.objects.create(conversation=conversation, user=user, device_id=body["deviceId"], device=body)
    # Expired history cannot depend on these registries, including unsent local copies.
    # Cleanup here also permits a conversation to reopen after a long absence.
    Ciphertext.objects.filter(conversation=conversation, retain_until__lte=now()).delete()
    cutoff = now() - settings.MUVLK_RETENTION_SECONDS * 1000
    Session.objects.filter(conversation=conversation, snapshot__expiresAt__lt=cutoff, end_pending=False).delete()
    current = Session.objects.filter(conversation=conversation, ended_at=None).order_by("-snapshot__createdAt").first()
    snapshot = None
    if current:
        try:
            snapshot = control(f"/sessions/{current.pk}")
        except ChatError as error:
            if error.status_code != 404:
                raise
        if not snapshot or snapshot["state"] != "active" or snapshot["expiresAt"] <= now() + 15000:
            current.ended_at = now()
            current.save(update_fields=["ended_at"])
            snapshot = None
    if snapshot is None:
        # Keep all unexpired history registries. Never silently drop decryptable history.
        require(Session.objects.filter(conversation=conversation).count() < 128, "chat_session_capacity", 409)
        previous = Session.objects.filter(conversation=conversation).order_by("-snapshot__createdAt").first()
        creation_scope = ref.pk if ref.kind == "booking" else f"direct-{ref.pk}"
        creation_key = hashlib.sha256(f"gharwork:{settings.MUVLK_APP_ID}:{creation_scope}:{previous.pk if previous else 'initial'}".encode()).hexdigest()
        snapshot = control("/sessions", "POST", {"ttlSeconds": 86400, "maxParticipants": 2}, idempotency_key=creation_key)
        remember_snapshot(conversation, snapshot)
    enroll_offline_peer(scope, conversation, user, request_origin, snapshot)
    # The SDK checks its ten-minute grant limit against the browser clock.
    grant = control(f'/sessions/{snapshot["sessionId"]}/participants', "POST", {**body, "ttlSeconds": 540, "operations": ["signaling:join", "signaling:send"]})
    snapshot = control(f'/sessions/{snapshot["sessionId"]}')
    remember_snapshot(conversation, snapshot)
    return {"grant": grant, "session": snapshot}


def fetch_session(user, ref, session_id):
    membership(user, ref, live=True)
    require(Session.objects.filter(pk=session_id, ended_at=None, **lookup(ref, "conversation")).exists(), "chat_session_scope", 404)
    snapshot = control(f"/sessions/{session_id}")
    return snapshot


@transaction.atomic
def refresh_peer(user, ref, session_id, request_origin):
    scope = membership(user, ref, live=True, lock=True)
    enrollment = Enrollment.objects.filter(user=user, revoked=False, **lookup(ref, "conversation")).select_related("conversation").first()
    require(enrollment and request_origin == enrollment.device["origin"] and request_origin in settings.MUVLK_ALLOWED_ORIGINS,
            "chat_device_not_approved", 403)
    require(Session.objects.filter(pk=session_id, conversation=enrollment.conversation, ended_at=None).exists(), "chat_session_scope", 404)
    snapshot = control(f"/sessions/{session_id}")
    if enroll_offline_peer(scope, enrollment.conversation, user, request_origin, snapshot):
        snapshot = control(f"/sessions/{session_id}")
        remember_snapshot(enrollment.conversation, snapshot)
    return snapshot


def enrolled_for(user, ref, device, request_origin):
    membership(user, ref)
    enrollment_checked(user, device, request_origin)
    enrolled = Enrollment.objects.filter(user=user, revoked=False, device=device, **lookup(ref, "conversation")).select_related("conversation__booking").first()
    require(enrolled is not None, "chat_device_not_approved", 403)
    return enrolled


def challenge(user, ref, device, request_origin):
    enrolled = enrolled_for(user, ref, device, request_origin)
    DeviceAccess.objects.filter(expires_at__lte=now()).delete()
    require(DeviceAccess.objects.filter(enrollment=enrolled, kind="challenge").count() < 8, "chat_challenge_limit", 429)
    token = secrets.token_urlsafe(32)
    DeviceAccess.objects.create(digest=hashlib.sha256(token.encode()).hexdigest(), enrollment=enrolled, kind="challenge", expires_at=now() + 30000)
    return {"challenge": token, "message": "gharwork-history-v1:" + token}


@transaction.atomic
def history_authorize(user, ref, body, request_origin):
    exact(body, {"scope", "enrollment", "challenge", "signature"})
    enrolled = enrolled_for(user, ref, body["enrollment"], request_origin)
    expected = scope_for(enrolled.conversation, enrolled)
    require(body["scope"] == expected, "chat_history_scope", 403)
    decode(body["challenge"], 32)
    entry = DeviceAccess.objects.select_for_update().filter(digest=hashlib.sha256(body["challenge"].encode()).hexdigest(), enrollment=enrolled, kind="challenge", expires_at__gt=now()).first()
    require(entry is not None, "chat_device_proof", 403)
    try:
        Ed25519PublicKey.from_public_bytes(decode(enrolled.device["authenticationPublicKey"], 32)).verify(decode(body["signature"], 64), ("gharwork-history-v1:" + body["challenge"]).encode())
    except (ValueError, InvalidSignature):
        raise ChatError("chat_device_proof", 403) from None
    entry.delete()
    token = secrets.token_urlsafe(32)
    expires = now() + 120000
    DeviceAccess.objects.create(digest=hashlib.sha256(token.encode()).hexdigest(), enrollment=enrolled, kind="history", expires_at=expires)
    sessions = list(Session.objects.filter(conversation=enrolled.conversation).order_by("snapshot__createdAt"))
    active = next((s for s in reversed(sessions) if s.ended_at is None and s.snapshot["expiresAt"] > now()), None)
    can_send = is_live(enrolled.conversation) and active is not None
    return {"version": 1, "scope": expected, "participantId": participant(user.pk), "origin": request_origin,
            "token": token, "expiresAt": expires, "permissions": ["read", "write", "delete"], "canSend": can_send,
            "retentionSeconds": settings.MUVLK_RETENTION_SECONDS,
            "sessions": [{"sessionId": s.pk, "devices": s.snapshot["devices"]} for s in sessions],
            **({"activeSessionId": active.pk} if can_send else {})}


def storage_access(user, ref, body, token, request_origin, write=False):
    membership(user, ref, live=write)
    require(isinstance(token, str) and len(token) == 43, "chat_history_access", 403)
    access = DeviceAccess.objects.filter(digest=hashlib.sha256(token.encode()).hexdigest(), kind="history", expires_at__gt=now(), enrollment__user=user, enrollment__revoked=False, **lookup(ref, "enrollment__conversation")).select_related("enrollment__conversation").first()
    require(access is not None, "chat_history_access", 403)
    enrolled = access.enrollment
    require(request_origin == enrolled.device["origin"] and request_origin in settings.MUVLK_ALLOWED_ORIGINS, "chat_origin", 403)
    require(body["scope"] == scope_for(enrolled.conversation, enrolled), "chat_history_scope", 403)
    return enrolled


def validate_envelope(envelope, enrolled, sessions):
    exact(envelope, ENVELOPE_FIELDS)
    require(envelope["version"] == 1 and envelope["purpose"] == "muvlk-history-v1" and envelope["algorithm"] == "crypto_box_curve25519xsalsa20poly1305")
    require(envelope["appId"] == settings.MUVLK_APP_ID and envelope["conversationId"] == enrolled.conversation.public_id, "chat_history_scope", 403)
    ident(envelope["id"])
    ident(envelope["sessionId"], 43)
    session = sessions.get(envelope["sessionId"])
    require(session is not None, "chat_history_session", 403)
    for key in ("sender", "recipient", "target"):
        exact(envelope[key], DEVICE_FIELDS | {"peerId"})
        require(envelope[key] in session.snapshot["devices"], "chat_history_device", 403)
    sender, recipient, target = (envelope[k] for k in ("sender", "recipient", "target"))
    require(envelope["copy"] in ("recipient", "sender") and target["peerId"] != sender["peerId"])
    require((envelope["copy"] == "recipient" and target == recipient) or (envelope["copy"] == "sender" and sender == recipient))
    # The sender may upload its two copies; the recipient may save only its received copy.
    own = {**enrolled.device}
    owns_sender = all(sender.get(k) == v for k, v in own.items())
    owns_recipient = all(recipient.get(k) == v for k, v in own.items())
    require(owns_sender or (owns_recipient and envelope["copy"] == "recipient"), "chat_history_author", 403)
    for field in ("createdAt", "liveExpiresAt", "retainUntil"):
        require(type(envelope[field]) is int)
    created, live, retain = (envelope[k] for k in ("createdAt", "liveExpiresAt", "retainUntil"))
    require(session.snapshot["createdAt"] <= created <= now() + 5000 and created <= live <= created + 60000 and live <= session.snapshot["expiresAt"])
    require(session.ended_at is None or created <= session.ended_at, "chat_history_ended", 403)
    require(now() < retain <= created + settings.MUVLK_RETENTION_SECONDS * 1000)
    decode(envelope["nonce"], 24)
    require(isinstance(envelope["ciphertext"], str) and len(envelope["ciphertext"]) <= 65536 and len(decode(envelope["ciphertext"])) >= 16)
    serialized = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode()
    require(len(serialized) <= 65536)
    return serialized


@transaction.atomic
def storage(user, ref, action, body, token, request_origin):
    if action == "save":
        membership(user, ref, live=True, lock=True)
    exact(body, {"scope", *({"envelopes"} if action == "save" else {"query"} if action == "list" else set())})
    enrolled = storage_access(user, ref, body, token, request_origin, write=action == "save")
    conversation = Conversation.objects.select_for_update().get(pk=enrolled.conversation_id)
    rows = Ciphertext.objects.filter(conversation=conversation)
    own = rows.filter(recipient=user, device_id=enrolled.device_id)
    if action == "delete":
        own.delete()
        return {"deleted": True}
    if action == "save":
        envelopes = body["envelopes"]
        require(isinstance(envelopes, list) and 1 <= len(envelopes) <= 2)
        for envelope in envelopes:
            require(isinstance(envelope, dict))
            ident(envelope.get("id"))
        require(len({e["id"] for e in envelopes}) == 1)
        sessions = {s.pk: s for s in Session.objects.filter(conversation=conversation)}
        rows.filter(retain_until__lte=now()).delete()
        inserted = False
        recipient_saved = False
        members = {participant(e.user_id): e for e in Enrollment.objects.filter(conversation=conversation, revoked=False)}
        for envelope in envelopes:
            serialized = validate_envelope(envelope, enrolled, sessions)
            recipient = members.get(envelope["recipient"]["participantId"])
            require(recipient and recipient.device_id == envelope["recipient"]["deviceId"], "chat_history_recipient", 403)
            digest = hashlib.sha256(serialized).hexdigest()
            previous = rows.filter(recipient_id=recipient.user_id, device_id=recipient.device_id, message_id=envelope["id"]).first()
            if previous:
                require(previous.digest == digest, "chat_ciphertext_conflict", 409)
                continue
            require(rows.count() < 10000 and (rows.aggregate(total=Sum("byte_size"))["total"] or 0) + len(serialized) <= 33554432, "chat_storage_capacity", 429)
            Ciphertext.objects.create(conversation=conversation, recipient_id=recipient.user_id, device_id=recipient.device_id, message_id=envelope["id"], envelope=envelope, digest=digest, byte_size=len(serialized), retain_until=envelope["retainUntil"])
            inserted = True
            recipient_saved |= envelope["copy"] == "recipient"
        if recipient_saved and not conversation.booking_id and not conversation.has_messages:
            conversation.has_messages = True
            conversation.save(update_fields=["has_messages"])
        if inserted:
            sent_at = datetime.fromtimestamp(min(now(), max(e["createdAt"] for e in envelopes)) / 1000, dt_timezone.utc)
            Conversation.objects.filter(pk=conversation.pk).filter(Q(last_activity__lt=sent_at) | Q(last_activity__isnull=True)).update(last_activity=sent_at)
        return {"inserted": inserted}
    require(action == "list")
    query = body["query"]
    require(isinstance(query, dict) and set(query) <= {"limit", "direction", "cursor"})
    limit, direction = query.get("limit", 50), query.get("direction", "older")
    require(type(limit) is int and 1 <= limit <= 50 and direction in ("older", "newer"))
    edge = 2**63 - 1 if direction == "older" else 0
    cursor = query.get("cursor")
    if cursor:
        require(isinstance(cursor, str) and len(cursor) <= 2048)
        try:
            decoded = signing.loads(cursor, salt="gharwork-chat-cursor-v1")
        except signing.BadSignature:
            raise ChatError("chat_cursor", 403) from None
        require(decoded["scope"] == body["scope"] and decoded["direction"] == direction, "chat_cursor_scope", 403)
        edge = decoded["edge"]
    matching = own.filter(retain_until__gt=now()).filter(**{"id__lt" if direction == "older" else "id__gt": edge}).order_by("-id" if direction == "older" else "id")
    page = list(matching[:limit + 1])
    selected = page[:limit]
    result = {"version": 1, "envelopes": [row.envelope for row in selected]}
    if direction == "newer" or len(page) > limit:
        result["cursor"] = signing.dumps({"scope": body["scope"], "direction": direction, "edge": selected[-1].pk if selected else edge}, salt="gharwork-chat-cursor-v1")
    return result
