from apps.chat.models import Conversation, Report
from .base import BASE, AdminTestCase

URL = BASE + "chat-reports/"


class ChatReportTests(AdminTestCase):
    def setUp(self):
        super().setUp()
        self.reporter, self.reported = self.customer, self.worker
        thread = Conversation.objects.create(customer=self.reporter, worker=self.reported)
        self.report = Report.objects.create(
            conversation=thread, reporter=self.reporter, reported=self.reported,
            reason="SPAM", details="Keeps sending offers",
        )

    def test_list_filters_and_never_exposes_messages(self):
        row = self.client.get(URL).data["data"][0]
        self.assertEqual((row["reporter"]["name"], row["reported"]["name"]), ("Ali Customer", "Usman Worker"))
        self.assertEqual((row["reason_label"], row["details"]), ("Spam", "Keeps sending offers"))
        self.assertNotIn("conversation", row)
        self.assertEqual(self.client.get(URL, {"resolved": "true"}).data["pagination"]["count"], 0)
        self.assertEqual(self.client.get(URL, {"reason": "spam", "search": "usman"}).data["pagination"]["count"], 1)
        self.assertEqual(self.client.get(URL, {"reason": "nonsense"}).status_code, 400)
        self.assertEqual(self.client.get(URL, {"resolved": "maybe"}).status_code, 400)

    def test_resolve_and_reopen(self):
        url = f"{URL}{self.report.pk}/resolve/"
        self.assertTrue(self.client.post(url, {"resolved": True}, format="json").data["data"]["resolved"])
        self.assertFalse(self.client.post(url, {"resolved": False}, format="json").data["data"]["resolved"])
        self.assertEqual(self.client.post(url, {"resolved": "yes"}, format="json").status_code, 400)
        self.assertEqual(self.client.post(f"{URL}999999/resolve/", {"resolved": True}, format="json").status_code, 404)

    def test_only_admin_can_read_reports(self):
        self.client.force_authenticate(self.reporter)
        self.assertEqual(self.client.get(URL).status_code, 403)
