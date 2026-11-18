import logging
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied as DjangoPermissionDenied
from django.db.models import ProtectedError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import (
    AuthenticationFailed,
    NotAuthenticated,
    NotFound,
    PermissionDenied as DRFPermissionDenied,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.common.exceptions import (
    AuthenticationDomainError,
    ConflictDomainError,
    DomainError,
    ForbiddenDomainError,
    NotFoundDomainError,
    ValidationDomainError,
)

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    # First, let DRF try to handle it
    response = exception_handler(exc, context)

    # 1. Handled by DRF natively
    if response is not None:
        if isinstance(exc, ValidationError):
            message = "Validation failed."
            data = response.data
        else:
            detail = response.data.get("detail") if isinstance(response.data, dict) else None
            message = str(detail) if detail else "Request failed."
            data = None

        response.data = {"success": False, "message": message, "data": data}
        return response

    # 2. Domain & Known standard exceptions
    if isinstance(exc, ValidationDomainError):
        return Response(
            {"success": False, "message": exc.message, "data": exc.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if isinstance(exc, AuthenticationDomainError):
        return Response(
            {"success": False, "message": exc.message, "data": None},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    if isinstance(exc, (ForbiddenDomainError, PermissionError, DjangoPermissionDenied)):
        return Response(
            {"success": False, "message": getattr(exc, "message", str(exc)) or "Permission denied.", "data": None},
            status=status.HTTP_403_FORBIDDEN,
        )

    if isinstance(exc, (NotFoundDomainError, ObjectDoesNotExist, Http404)):
        return Response(
            {"success": False, "message": getattr(exc, "message", str(exc)) or "Resource not found.", "data": None},
            status=status.HTTP_404_NOT_FOUND,
        )

    if isinstance(exc, ConflictDomainError):
        return Response(
            {"success": False, "message": exc.message, "data": getattr(exc, "errors", None)},
            status=status.HTTP_409_CONFLICT,
        )

    if isinstance(exc, ProtectedError):
        return Response(
            {
                "success": False,
                "message": "This record is linked to jobs or bookings and cannot be deleted.",
                "data": None,
            },
            status=status.HTTP_409_CONFLICT,
        )

    if isinstance(exc, ValueError):
        return Response(
            {"success": False, "message": str(exc), "data": None},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # 3. Unhandled unexpected exceptions
    logger.exception("Unhandled server error: %s", exc)

    if getattr(settings, "DEBUG", False):
        # In debug mode, let standard Django traceback run or return detailed error
        return None

    # In production (DEBUG=False), never leak stack traces, SQL, or internal details
    return Response(
        {
            "success": False,
            "message": "An unexpected error occurred. Please try again later.",
            "data": None,
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )