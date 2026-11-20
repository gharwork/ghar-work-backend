import json
from urllib.parse import urlsplit
import requests
from django.conf import settings
from rest_framework.exceptions import APIException


class ChatError(APIException):
    def __init__(self, code, status=400):
        self.status_code = status
        super().__init__(code, code=code)


def require(condition, code="chat_invalid", status=400):
    if not condition:
        raise ChatError(code, status)


def control(path, method="GET", payload=None, idempotency_key=None):
    base = settings.MUVLK_CONTROL_URL.rstrip("/")
    parsed = urlsplit(base)
    require(parsed.scheme == "https" or (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost")), "chat_control_configuration", 503)
    require(not parsed.username and not parsed.password and not parsed.query and not parsed.fragment and parsed.path in ("", "/"), "chat_control_configuration", 503)
    api_key = getattr(settings, "MUVLK_API_KEY", "")
    legacy_secret = settings.MUVLK_APPLICATION_SECRET
    require(not (api_key and legacy_secret and api_key != legacy_secret), "chat_control_configuration", 503)
    credential = api_key or legacy_secret
    require(settings.MUVLK_APP_ID and credential, "chat_not_configured", 503)
    headers = {"Authorization": "Bearer " + credential, "X-Muvlk-Application": settings.MUVLK_APP_ID}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    try:
        with requests.request(method, base + "/api/v1/integration" + path, json=payload,
                              headers=headers,
                              timeout=(3, 8), allow_redirects=False, stream=True) as response:
            content = bytearray()
            for chunk in response.iter_content(8192):
                content.extend(chunk)
                require(len(content) <= 131072, "chat_authority_response", 502)
            if response.status_code in (401, 403, 426):
                codes = {401: "chat_authority_credentials", 403: "chat_authority_permissions", 426: "chat_authority_configuration"}
                raise ChatError(codes[response.status_code], 503)
            if response.status_code == 404:
                value = json.loads(content)
                error = value.get("error", {}) if isinstance(value, dict) else {}
                missing = isinstance(error, dict) and error.get("code") == "not_found" and error.get("message") == "Session not found."
                require(path != "/sessions" and missing, "chat_authority_unavailable", 503)
                raise ChatError("chat_session_missing", 404)
            require(response.ok and response.status_code < 300, "chat_authority_unavailable", 503)
            value = json.loads(content)
            require(isinstance(value, dict) and value.get("success") is True and isinstance(value.get("data"), dict), "chat_authority_response", 502)
            return value["data"]
    except (requests.RequestException, ValueError):
        raise ChatError("chat_authority_unavailable", 503) from None
