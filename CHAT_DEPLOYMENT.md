# Booking chat activation

Accepted booking participants can use end-to-end encrypted messages. Completed
bookings keep follow-up chat; cancelled bookings retain readable history. An
existing enrolled recipient can be offline when text is saved. Sender/recipient
ciphertext copies are saved atomically, and malformed copies roll back the save.
Conversation identity survives session rotation; history retention is 30 days.

## Backend configuration

Use .env.chat.example for backend server settings. The supplied credential is
configured locally in this repository's ignored .env. A Git push does not copy
that file into Vercel. Configure MUVLK_ENABLED, MUVLK_APP_ID and MUVLK_API_KEY in
the GharWork backend projects or environment scopes serving develop and main. Register https://gharwork-dev.vercel.app and https://gharwork.vercel.app in the provider application. Set ENVIRONMENT=development for develop and ENVIRONMENT=production for main. Keep
MUVLK_APPLICATION_SECRET empty with the supplied SDK API key. Credentials must
never be placed in frontend VITE_ variables or returned by chat bootstrap.

MUVLK_CONTROL_ORIGIN is supported; explicit MUVLK_CONTROL_URL takes precedence.
The default signaling URL follows the authority using wss:// and /v1. Configure
exact MUVLK_ALLOWED_ORIGINS and the same browser origins in Django CORS and the
Muvlk SDK application. Localhost and 127.0.0.1 are different origins.

## Verified provider state on November 20, 2026

The user configured TRUST_PROXY=1 and the matching console/Render registry
settings on Muvlk. The supplied key/app is now accepted. Session creation,
registry reads, a device grant for https://gharwork-dev.vercel.app, and temporary
session cleanup all passed. This Django backend also passed hosted authentication
and registry-read verification. Earlier HTTP 426/registry HTTP 503 blockers have
been resolved.

The full hosted browser run is still pending because http://localhost:5173 is
not registered in the SDK application's allowed origins (HTTP 403). Local
verification passed 122 backend tests, 35 frontend tests, the production build,
and 15 actual two-browser SDK chat scenarios. These do not establish PostgreSQL
concurrency, real-phone media, or two-network TURN acceptance.

## Safe hosted verification

Using the application's normal Django environment:

```powershell
python manage.py chat_check_muvlk
python manage.py chat_check_muvlk --exercise --origin https://gharwork-dev.vercel.app
```

The default command verifies authentication/read access without creating a
session. --exercise creates a short-lived synthetic session, enrolls one device,
and revokes the session in a finally block. It never modifies GharWork bookings
or messages. Safe local error codes identify provider credentials, permissions,
and TLS proxy configuration; provider bodies and secrets are not returned.

## Release

Vercel runs prepare_deploy on develop and on the production deployment of main. Schedule daily python manage.py chat_maintenance. Do not deploy synthetic
test settings. Register tested STUN/TURN for cross-network calls. Files/calls need
both participants in the same conversation; files are live-only up to 8 MiB.
Keep the original encrypted device vault and passphrase; automatic recovery onto
a new browser is not implemented.
