from decouple import config
from django.db import transaction
from django.contrib.auth import get_user_model
from django.contrib.auth.models import update_last_login
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from rest_framework.permissions import AllowAny
from rest_framework.views import APIView
from rest_framework import status

from apps.common.api_response_builder import ApiResponse

from ..serializers import GoogleAuthSerializer, UserSerializer
from ..services import auth_service
from ..services.role_service import signup_role

User = get_user_model()


class GoogleAuthView(APIView):
    permission_classes = [AllowAny]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.auth_service_instance = auth_service.AuthService()

    def post(self, request):
        serializer = GoogleAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        google_token = serializer.validated_data["id_token"]

        try:
            google_data = id_token.verify_oauth2_token(
                google_token, google_requests.Request(), config("GOOGLE_CLIENT_ID"),
            )
        except ValueError:
            return ApiResponse.error(message="Invalid Google token.", status_code=status.HTTP_400_BAD_REQUEST)

        google_id = google_data.get("sub")
        email = google_data.get("email")
        email_verified = google_data.get("email_verified", False)

        if not google_id:
            return ApiResponse.error(message="Google ID is missing.", status_code=status.HTTP_400_BAD_REQUEST)
        if not email:
            return ApiResponse.error(message="Google account email is missing.", status_code=status.HTTP_400_BAD_REQUEST)
        if not email_verified:
            return ApiResponse.error(message="Google email is not verified.", status_code=status.HTTP_400_BAD_REQUEST)

        email = email.lower()
        user = User.objects.filter(google_id=google_id).first()

        if user:
            if not user.is_active:
                return ApiResponse.error(message="This account is inactive.", status_code=status.HTTP_403_FORBIDDEN)

            user.is_verified = True
            user.save(update_fields=["is_verified", "updated_at"])

            tokens = self.auth_service_instance.create_tokens_for_user(user)
            update_last_login(None, user)

            return ApiResponse.success(
                message="Login Successful",
                data={"is_new_user": False, "user": UserSerializer(user).data, "tokens": tokens},
            )

        existing_email_user = User.objects.filter(email=email).first()
        if existing_email_user:
            return ApiResponse.error(
                message="An account with this email already exists. Please log in using your existing account.",
                status_code=status.HTTP_409_CONFLICT,
            )

        with transaction.atomic():
            user = User.objects.create_user(
                role=signup_role(request.data.get("role_key")),
                email=email,
                first_name=google_data.get("given_name", ""),
                last_name=google_data.get("family_name", ""),
                google_id=google_id,
                is_active=True,
                is_verified=True,
            )

            tokens = self.auth_service_instance.create_tokens_for_user(user)
            update_last_login(None, user)

            return ApiResponse.success(
                message="Account created successfully.",
                data={"is_new_user": True, "user": UserSerializer(user).data, "tokens": tokens},
                status_code=status.HTTP_201_CREATED,
            )
