import base64
import hashlib
import secrets
from unittest.mock import MagicMock, patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.test import TestCase
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.roles.models import Role
from apps.categories.models import ServiceCategory
from apps.profiles.models import CustomerProfile, WorkerProfile
from apps.job_listings.models import JobListing
from apps.bookings.models import Booking
from .control import ChatError, control
from .models import Conversation, Enrollment, Session, DeviceAccess, Ciphertext
from .services import now, scope_for

def b64(value):
    return base64.urlsafe_b64encode(value).decode().rstrip("=")

def fixture():
    customer_role, _ = Role.objects.get_or_create(role_key="CUSTOMER", defaults={"role_display_name": "Customer"})
    worker_role, _ = Role.objects.get_or_create(role_key="WORKER", defaults={"role_display_name": "Worker"})
    customer = User.objects.create_user(email="customer@example.invalid", role=customer_role, first_name="Test", last_name="Customer", is_verified=True)
    worker = User.objects.create_user(email="worker@example.invalid", role=worker_role, first_name="Test", last_name="Worker", is_verified=True)
    outsider = User.objects.create_user(email="outsider@example.invalid", role=customer_role, first_name="Test", last_name="Outsider")
    cp = CustomerProfile.objects.create(user=customer, first_name="Test", last_name="Customer")
    wp = WorkerProfile.objects.create(user=worker, first_name="Test", last_name="Worker", cnic_number="synthetic-test-only", starting_price=1500)
    category = ServiceCategory.objects.create(service_name="Test repair", service_key="TEST_REPAIR")
    wp.categories.add(category)
    listing = JobListing.objects.create(customer_profile=cp, service_category=category, title="Synthetic repair booking", formatted_address="Local test only")
    booking = Booking.objects.create(customer_profile=cp, worker_profile=wp, job_listing=listing, price_snapshot=1500, formatted_address="Local test only", status="IN_PROGRESS")
    return customer, worker, outsider, booking


class ChatTests(TestCase):
    def setUp(self):
        self.customer, self.worker, self.outsider, self.booking = fixture()
        self.client = APIClient()
        self.client.force_authenticate(self.customer)
        self.origin = "http://127.0.0.1:5188"
        self.base = f"/api/v1/chat/bookings/{self.booking.pk}/"
        self.conversation = Conversation.objects.create(booking=self.booking)
        self.keys = [Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()]
        self.devices = []
        for i, user in enumerate((self.customer, self.worker)):
            d = {"participantId": f"gw_{user.pk}", "deviceId": f"device_{i}", "origin": self.origin,
                 "authenticationPublicKey": b64(self.keys[i].public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)), "encryptionPublicKey": b64(secrets.token_bytes(32))}
            Enrollment.objects.create(conversation=self.conversation, user=user, device_id=d["deviceId"], device=d)
            self.devices.append({**d, "peerId": str(i + 1) * 32})
        self.session_id = b64(secrets.token_bytes(32))
        Session.objects.create(id=self.session_id, conversation=self.conversation, snapshot={"appId": "gharwork-local", "sessionId": self.session_id, "devices": self.devices, "createdAt": now() - 10000, "expiresAt": now() + 86400000, "state": "active"})
        self.enrolled = Enrollment.objects.get(user=self.customer)
        self.scope = scope_for(self.conversation, self.enrolled)
        self.token = secrets.token_urlsafe(32)
        DeviceAccess.objects.create(digest=hashlib.sha256(self.token.encode()).hexdigest(), enrollment=self.enrolled, kind="history", expires_at=now() + 120000)

    def post(self, action, data):
        return self.client.post(self.base + action, data, format="json", HTTP_ORIGIN=self.origin, HTTP_X_MUVLK_HISTORY=self.token)

    def envelope(self, sender_copy=False):
        created = now()
        return {"version": 1, "purpose": "muvlk-history-v1", "algorithm": "crypto_box_curve25519xsalsa20poly1305", "appId": "gharwork-local", "conversationId": self.conversation.public_id,
                "sessionId": self.session_id, "id": "message_1", "sender": self.devices[0], "recipient": self.devices[0 if sender_copy else 1], "target": self.devices[1],
                "copy": "sender" if sender_copy else "recipient", "createdAt": created, "liveExpiresAt": created + 50000, "retainUntil": created + 60000,
                "nonce": b64(secrets.token_bytes(24)), "ciphertext": b64(secrets.token_bytes(48))}

    def test_authentication_and_booking_membership(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/v1/chat/bootstrap/").status_code, 401)
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.post("authorize/", {}).status_code, 404)
        self.assertEqual(self.post("history/list/", {"scope": self.scope, "query": {}}).status_code, 404)

    def test_immutable_enrollment_and_origin(self):
        device = dict(self.enrolled.device)
        device["encryptionPublicKey"] = b64(secrets.token_bytes(32))
        self.assertEqual(self.post("authorize/", device).status_code, 409)
        device["origin"] = "https://foreign.example"
        self.assertEqual(self.post("authorize/", device).status_code, 403)

    def test_history_requires_proof_and_prevents_replay(self):
        challenge = self.post("history/challenge/", self.enrolled.device).data["data"]
        body = {"scope": self.scope, "enrollment": self.enrolled.device, "challenge": challenge["challenge"], "signature": b64(self.keys[0].sign(challenge["message"].encode()))}
        self.assertEqual(self.post("history/authorize/", body).status_code, 200)
        self.assertEqual(self.post("history/authorize/", body).status_code, 403)

    def test_invalid_proof_rejected(self):
        challenge = self.post("history/challenge/", self.enrolled.device).data["data"]
        body = {"scope": self.scope, "enrollment": self.enrolled.device, "challenge": challenge["challenge"], "signature": b64(self.keys[1].sign(challenge["message"].encode()))}
        self.assertEqual(self.post("history/authorize/", body).status_code, 403)

    def test_atomic_idempotent_copies_and_conflict(self):
        body = {"scope": self.scope, "envelopes": [self.envelope(), self.envelope(True)]}
        self.assertEqual(self.post("history/save/", body).data["data"], {"inserted": True})
        self.assertEqual(self.post("history/save/", body).data["data"], {"inserted": False})
        body["envelopes"][1]["ciphertext"] = b64(secrets.token_bytes(48))
        self.assertEqual(self.post("history/save/", body).status_code, 409)
        self.assertEqual(Ciphertext.objects.count(), 2)
        self.assertEqual(len(self.post("history/list/", {"scope": self.scope, "query": {}}).data["data"]["envelopes"]), 1)

    def test_plaintext_and_foreign_scope_rejected(self):
        e = self.envelope(); e["text"] = "must not enter database"
        self.assertEqual(self.post("history/save/", {"scope": self.scope, "envelopes": [e]}).status_code, 400)
        self.assertEqual(self.post("history/list/", {"scope": {**self.scope, "deviceId": "other"}, "query": {}}).status_code, 403)
        self.assertEqual(Ciphertext.objects.count(), 0)

    def test_terminal_booking_disables_send_but_keeps_history(self):
        with patch("apps.chat.signals.control"):
            self.booking.status = "DONE"; self.booking.save()
        self.assertEqual(self.post("authorize/", self.enrolled.device).status_code, 403)
        self.assertEqual(self.post("history/save/", {"scope": self.scope, "envelopes": [self.envelope()]}).status_code, 403)
        self.assertEqual(self.post("history/list/", {"scope": self.scope, "query": {}}).status_code, 200)
        self.assertIsNotNone(Session.objects.get(pk=self.session_id).ended_at)

    def test_revoked_and_expired_history_tokens(self):
        self.enrolled.revoked = True; self.enrolled.save()
        self.assertEqual(self.post("history/list/", {"scope": self.scope, "query": {}}).status_code, 403)
        self.enrolled.revoked = False; self.enrolled.save()
        DeviceAccess.objects.update(expires_at=now() - 1)
        self.assertEqual(self.post("history/list/", {"scope": self.scope, "query": {}}).status_code, 403)

    def test_cursor_scope_and_own_copy_delete(self):
        self.post("history/save/", {"scope": self.scope, "envelopes": [self.envelope(), self.envelope(True)]})
        page = self.post("history/list/", {"scope": self.scope, "query": {"direction": "newer"}}).data["data"]
        self.assertIn("cursor", page)
        self.assertEqual(self.post("history/list/", {"scope": self.scope, "query": {"cursor": page["cursor"], "direction": "older"}}).status_code, 403)
        self.post("history/delete/", {"scope": self.scope})
        self.assertEqual(Ciphertext.objects.count(), 1)
        self.assertEqual(Ciphertext.objects.first().recipient, self.worker)

    def test_inactive_peer_fails_closed(self):
        with patch("apps.chat.signals.control"):
            self.worker.is_active = False; self.worker.save()
        self.assertEqual(self.post("history/list/", {"scope": self.scope, "query": {}}).status_code, 403)


class ControlTests(TestCase):
    def call(self, *arguments):
        reply = MagicMock(status_code=404, ok=False)
        reply.__enter__.return_value = reply
        reply.iter_content.return_value = [b"{}"]
        with patch("apps.chat.control.requests.request", return_value=reply), self.settings(
                MUVLK_APP_ID="gharwork-local", MUVLK_APPLICATION_SECRET="synthetic", MUVLK_CONTROL_URL="http://127.0.0.1:5190"):
            with self.assertRaises(ChatError) as raised:
                control(*arguments)
        return raised.exception

    def test_missing_session_stays_not_found(self):
        self.assertEqual(self.call("/sessions/synthetic").status_code, 404)

    def test_disabled_authority_is_reported_as_unavailable(self):
        error = self.call("/sessions", "POST", {})
        self.assertEqual((error.status_code, error.detail.code), (503, "chat_authority_unavailable"))
