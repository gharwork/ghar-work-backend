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

    def test_completed_booking_keeps_follow_up_chat_and_history(self):
        self.booking.status = "DONE"; self.booking.save()
        self.assertEqual(self.post("history/save/", {"scope": self.scope, "envelopes": [self.envelope(), self.envelope(True)]}).status_code, 200)
        self.assertEqual(self.post("history/list/", {"scope": self.scope, "query": {}}).status_code, 200)
        self.assertIsNone(Session.objects.get(pk=self.session_id).ended_at)

    def test_cancelled_booking_disables_send_but_keeps_history(self):
        with patch("apps.chat.signals.control"):
            self.booking.status = "CANCELLED"; self.booking.save()
        self.assertEqual(self.post("authorize/", self.enrolled.device).status_code, 403)
        self.assertEqual(self.post("history/list/", {"scope": self.scope, "query": {}}).status_code, 200)

    def test_malformed_ciphertext_returns_validation_error_without_rows(self):
        for field, value in (("id", []), ("sessionId", {}), ("ciphertext", None)):
            envelope = self.envelope(); envelope[field] = value
            self.assertEqual(self.post("history/save/", {"scope": self.scope, "envelopes": [envelope]}).status_code, 400)
        self.assertEqual(Ciphertext.objects.count(), 0)

    def test_failed_second_copy_rolls_back_first_copy(self):
        recipient, sender = self.envelope(), self.envelope(True)
        sender["ciphertext"] = None
        self.assertEqual(self.post("history/save/", {"scope": self.scope, "envelopes": [recipient, sender]}).status_code, 400)
        self.assertEqual(Ciphertext.objects.count(), 0)

    def test_direct_thread_appears_only_after_recipient_copy_is_saved(self):
        self.conversation.booking = None
        self.conversation.customer = self.customer
        self.conversation.worker = self.worker
        self.conversation.started_by = self.customer
        self.conversation.save()
        self.booking.status = "PENDING_CONFIRMATION"
        self.booking.save()
        self.base = f"/api/v1/chat/threads/{self.conversation.pk}/"
        self.scope = scope_for(self.conversation, self.enrolled)

        def recipient_threads():
            recipient = APIClient()
            recipient.force_authenticate(self.worker)
            return recipient.get("/api/v1/chat/bootstrap/").data["data"]["conversations"]

        self.assertEqual(recipient_threads(), [])
        sender = self.envelope(True)
        self.assertEqual(self.post("history/save/", {"scope": self.scope, "envelopes": [sender]}).status_code, 200)
        self.assertEqual(recipient_threads(), [])
        recipient = self.envelope()
        self.assertEqual(self.post("history/save/", {"scope": self.scope, "envelopes": [recipient, {**sender, "ciphertext": None}]}).status_code, 400)
        self.assertEqual(recipient_threads(), [])
        self.assertEqual(self.post("history/save/", {"scope": self.scope, "envelopes": [recipient, sender]}).status_code, 200)
        self.assertEqual([record["threadId"] for record in recipient_threads()], [self.conversation.pk])
        Ciphertext.objects.all().delete()
        self.assertEqual([record["threadId"] for record in recipient_threads()], [self.conversation.pk])

    def test_conversation_reopens_after_a_year_with_same_approved_devices(self):
        self.booking.status = "DONE"; self.booking.save()
        future = now() + 366 * 86400000
        new_id = b64(secrets.token_bytes(32))
        snapshot = {"appId": "gharwork-local", "sessionId": new_id, "devices": self.devices, "createdAt": future, "expiresAt": future + 86400000, "state": "active"}
        def authority(path, method="GET", payload=None, **kwargs):
            return {} if path.endswith("/participants") else snapshot
        with patch("apps.chat.services.now", return_value=future), patch("apps.chat.services.control", side_effect=authority) as remote:
            response = self.post("authorize/", self.enrolled.device)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["session"]["sessionId"], new_id)
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(Enrollment.objects.count(), 2)
        self.assertEqual(Session.objects.count(), 1)
        self.assertTrue(any(call.args[:2] == ("/sessions", "POST") for call in remote.call_args_list))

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
    def test_sdk_api_key_is_used_only_in_backend_authorization_header(self):
        reply = MagicMock(status_code=200, ok=True)
        reply.__enter__.return_value = reply
        reply.iter_content.return_value = [b'{"success":true,"data":{"ready":true}}']
        with patch("apps.chat.control.requests.request", return_value=reply) as request, self.settings(
                MUVLK_APP_ID="gharwork-local", MUVLK_API_KEY="muvlk_sk_" + "a" * 64, MUVLK_APPLICATION_SECRET="", MUVLK_CONTROL_URL="http://127.0.0.1:5190"):
            self.assertEqual(control("/sessions/synthetic"), {"ready": True})
        self.assertEqual(request.call_args.kwargs["headers"]["Authorization"], "Bearer muvlk_sk_" + "a" * 64)

    def test_malformed_authority_response_is_rejected(self):
        reply = MagicMock(status_code=200, ok=True)
        reply.__enter__.return_value = reply
        reply.iter_content.return_value = [b"[]"]
        with patch("apps.chat.control.requests.request", return_value=reply), self.settings(
                MUVLK_APP_ID="gharwork-local", MUVLK_APPLICATION_SECRET="synthetic", MUVLK_CONTROL_URL="http://127.0.0.1:5190"):
            with self.assertRaises(ChatError) as raised:
                control("/sessions/synthetic")
        self.assertEqual(raised.exception.status_code, 502)

    def call(self, *arguments):
        reply = MagicMock(status_code=404, ok=False)
        reply.__enter__.return_value = reply
        reply.iter_content.return_value = [b'{"success":false,"error":{"code":"not_found","message":"Session not found."}}']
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


    def test_hosted_configuration_errors_use_safe_local_codes(self):
        for status, code in ((401, "chat_authority_credentials"), (403, "chat_authority_permissions"), (426, "chat_authority_configuration")):
            with self.subTest(status=status):
                reply = MagicMock(status_code=status, ok=False)
                reply.__enter__.return_value = reply
                reply.iter_content.return_value = [b'{"success":false,"error":{"message":"private provider details"}}']
                with patch("apps.chat.control.requests.request", return_value=reply), self.settings(
                        MUVLK_APP_ID="gharwork-local", MUVLK_API_KEY="", MUVLK_APPLICATION_SECRET="synthetic", MUVLK_CONTROL_URL="https://muvlk.onrender.com"):
                    with self.assertRaises(ChatError) as raised:
                        control("/sessions", "POST", {})
                self.assertEqual((raised.exception.status_code, raised.exception.detail.code), (503, code))
                self.assertNotIn("private", str(raised.exception.detail))

    def test_management_check_reports_provider_configuration(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError
        with patch("apps.chat.management.commands.chat_check_muvlk.control", side_effect=ChatError("chat_authority_configuration", 503)):
            with self.assertRaisesMessage(CommandError, "chat_authority_configuration"):
                call_command("chat_check_muvlk")

    def test_management_exercise_cleans_up_after_failed_enrollment(self):
        from django.core.management import call_command
        from django.core.management.base import CommandError
        from io import StringIO
        session_id = b64(secrets.token_bytes(32))
        replies = [{"sessionId": session_id, "appId": "gharwork-local"}, {}, ChatError("chat_authority_permissions", 503), {}]
        with patch("apps.chat.management.commands.chat_check_muvlk.control", side_effect=replies) as remote:
            with self.assertRaisesMessage(CommandError, "chat_authority_permissions"):
                call_command("chat_check_muvlk", exercise=True, origin="http://127.0.0.1:5188", stdout=StringIO())
        self.assertEqual(remote.call_args.args, ("/sessions/" + session_id, "DELETE"))


    def test_disabled_or_wrong_authority_cannot_verify_credentials(self):
        for body in (b'{}', b'{"success":false,"error":{"code":"not_found","message":"Integration is disabled."}}'):
            with self.subTest(body=body):
                reply = MagicMock(status_code=404, ok=False)
                reply.__enter__.return_value = reply
                reply.iter_content.return_value = [body]
                with patch("apps.chat.control.requests.request", return_value=reply), self.settings(
                        MUVLK_APP_ID="gharwork-local", MUVLK_API_KEY="", MUVLK_APPLICATION_SECRET="synthetic", MUVLK_CONTROL_URL="http://127.0.0.1:5190"):
                    with self.assertRaises(ChatError) as raised:
                        control("/sessions/synthetic")
                self.assertEqual((raised.exception.status_code, raised.exception.detail.code), (503, "chat_authority_unavailable"))
