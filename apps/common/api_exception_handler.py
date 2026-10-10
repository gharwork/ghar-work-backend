from rest_framework.exceptions import ValidationError
from rest_framework.views import exception_handler


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)

    # None means DRF doesn't handle it (a real server error), so let Django return its 500.
    if response is None:
        return None

    if isinstance(exc, ValidationError):
        message = "Validation failed."
        data = response.data  # field-level errors, e.g. {"phone": ["Invalid phone number."]}
    else:
        detail = response.data.get("detail") if isinstance(response.data, dict) else None
        message = str(detail) if detail else "Request failed."
        data = None

    response.data = {"success": False, "message": message, "data": data}
    return response