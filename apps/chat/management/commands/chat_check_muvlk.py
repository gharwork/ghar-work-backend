"""Verify the configured authority without storing messages or exposing credentials."""
import secrets
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from apps.chat.control import ChatError, control
from apps.chat.services import decode
import base64


class Command(BaseCommand):
    help = 'Check Muvlk backend credentials; --exercise also tests a disposable session and device grant.'

    def add_arguments(self, parser):
        parser.add_argument('--exercise', action='store_true')
        parser.add_argument('--origin', help='Exact frontend origin registered with both GharWork and Muvlk')

    def handle(self, *args, **options):
        if not settings.MUVLK_ENABLED:
            raise CommandError('MUVLK_ENABLED is false.')
        if not options['exercise']:
            try:
                control('/sessions/' + secrets.token_urlsafe(32))
            except ChatError as error:
                if error.detail.code != 'chat_session_missing':
                    raise CommandError(str(error.detail.code)) from None
            self.stdout.write(self.style.SUCCESS('Muvlk backend authentication and registry-read permission verified.'))
            return
        origin = options['origin']
        if not origin or origin not in settings.MUVLK_ALLOWED_ORIGINS:
            raise CommandError('Provide --origin with an exact configured MUVLK_ALLOWED_ORIGINS entry.')
        session = None
        failure = None
        try:
            session = control('/sessions', 'POST', {'ttlSeconds': 120, 'maxParticipants': 2}, idempotency_key=secrets.token_urlsafe(24))
            decode(session['sessionId'], 32)
            if session.get('appId') != settings.MUVLK_APP_ID:
                raise CommandError('chat_registry')
            self.stdout.write('PASS: registered backend key created a temporary session')
            control('/sessions/' + session['sessionId'])
            public_key = lambda key: base64.urlsafe_b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode().rstrip('=')
            grant = control('/sessions/' + session['sessionId'] + '/participants', 'POST', {
                'participantId': 'gharwork_check', 'deviceId': secrets.token_urlsafe(24), 'origin': origin,
                'authenticationPublicKey': public_key(Ed25519PrivateKey.generate()),
                'encryptionPublicKey': public_key(X25519PrivateKey.generate()),
                'ttlSeconds': 60, 'operations': ['signaling:join', 'signaling:send'],
            })
            if grant.get('appId') != settings.MUVLK_APP_ID or grant.get('origin') != origin:
                raise CommandError('chat_registry')
            self.stdout.write('PASS: exact frontend origin enrolled a synthetic device')
        except ChatError as error:
            failure = str(error.detail.code)
        finally:
            if session:
                try:
                    control('/sessions/' + session['sessionId'], 'DELETE')
                    self.stdout.write('PASS: temporary hosted session revoked')
                except ChatError as error:
                    failure = 'Session cleanup failed: ' + str(error.detail.code)
        if failure:
            raise CommandError(failure)
        self.stdout.write(self.style.SUCCESS('Muvlk hosted control checks passed. No user messages or database rows were changed.'))
