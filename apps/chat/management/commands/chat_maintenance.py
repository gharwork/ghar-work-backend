from django.core.management.base import BaseCommand
from apps.chat.models import Ciphertext, DeviceAccess, Session
from apps.chat.services import now
from apps.chat.signals import end_session
from django.conf import settings


class Command(BaseCommand):
    help = "Prune expired ciphertext and retry pending Muvlk session invalidations."

    def handle(self, **options):
        Ciphertext.objects.filter(retain_until__lte=now()).delete()
        DeviceAccess.objects.filter(expires_at__lte=now()).delete()
        for session_id in Session.objects.filter(end_pending=True).values_list("pk", flat=True):
            end_session(session_id)
        # No remaining valid local/external envelope can reference these old registries.
        cutoff = now() - settings.MUVLK_RETENTION_SECONDS * 1000
        Session.objects.filter(snapshot__expiresAt__lt=cutoff, end_pending=False).delete()
        self.stdout.write("Chat retention and revocation maintenance completed.")
