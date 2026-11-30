import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from django.test import TestCase, override_settings
from rest_framework.test import APIClient


class GatewayDeliveryTests(TestCase):
    def test_gateway_rejection_allows_retry_and_accepted_code_signs_in(self):
        deliveries = []

        class Gateway(BaseHTTPRequestHandler):
            def do_POST(self):
                message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                deliveries.append((self.path, self.headers.get("Authorization"), message))
                self.send_response(503 if len(deliveries) == 1 else 202)
                self.end_headers()

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Gateway)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        from apps.roles.models import Role
        Role.objects.get_or_create(role_key="CUSTOMER", defaults={"role_display_name": "Customer"})
        client = APIClient()
        phone = "+923001234567"
        with override_settings(SMS_DEV_MODE=False, SMS_GATEWAY_USERNAME="fixture", SMS_GATEWAY_PASSWORD="fixture",
                               SMS_GATEWAY_URL=f"http://127.0.0.1:{server.server_port}",
                               SMS_GATEWAY_SIM_NUMBER=2, SMS_GATEWAY_ACTIVE_WITHIN_HOURS=0):
            self.assertEqual(client.post("/api/v1/phone/request-otp/", {"phone": phone}).status_code, 502)
            sent = client.post("/api/v1/auth/phone/request-otp/", {"phone": phone})
            self.assertEqual(sent.status_code, 200)
            path, auth, body = deliveries[-1]
            self.assertEqual(path, "/3rdparty/v1/message")
            self.assertTrue(auth.startswith("Basic "))
            self.assertEqual(body["phoneNumbers"], [phone])
            self.assertEqual(body["simNumber"], 2)
            code = re.search(r"\b\d{6}\b", body["textMessage"]["text"]).group()
            self.assertNotIn(code, sent.content.decode())
            verified = client.post("/api/v1/phone/verify-otp/", {"phone": phone, "code": code, "role_key": "CUSTOMER"})
            self.assertEqual(verified.status_code, 201)
            client.credentials(HTTP_AUTHORIZATION="Bearer " + verified.data["data"]["tokens"]["access"])
            self.assertEqual(client.get("/api/v1/auth/me/").data["data"]["phone"], phone)
