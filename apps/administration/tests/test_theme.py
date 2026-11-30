from apps.administration.models import AuditAction, AuditLog, SiteTheme
from .base import BASE, AdminTestCase


class ThemeTests(AdminTestCase):
    public = "/api/v1/site/theme/"
    edit = BASE + "settings/theme/"
    colors = {"light_accent": "#18578b", "dark_accent": "#b6eaff"}

    def test_public_reads_defaults_and_then_published_colors(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.public).data["data"]["light_accent"], "#6821f7")
        self.assertFalse(SiteTheme.objects.exists())
        self.assertEqual(self.as_user(self.admin).put(self.edit, self.colors, format="json").status_code, 200)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.public).data["data"], self.colors)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.THEME_UPDATED).exists())

    def test_only_admin_can_publish_valid_colors(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.put(self.edit, self.colors, format="json").status_code, 401)
        for user in (self.worker, self.customer):
            self.assertEqual(self.as_user(user).put(self.edit, self.colors, format="json").status_code, 403)
        for invalid in ("red", "#123", "url(test)"):
            response = self.as_user(self.admin).put(self.edit, {**self.colors, "dark_accent": invalid}, format="json")
            self.assertEqual(response.status_code, 400)
        self.assertFalse(SiteTheme.objects.exists())
