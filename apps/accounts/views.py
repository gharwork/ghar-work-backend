from django.contrib.auth import get_user_model

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from decouple import config

from rest_framework import status

from rest_framework.permissions import (
    AllowAny,
    IsAuthenticated,
)

from rest_framework.views import APIView

from rest_framework_simplejwt.exceptions import (
    TokenError,
)

from rest_framework_simplejwt.tokens import (
    RefreshToken,
)

from apps.common.api_response_builder import ApiResponse

from .models import OTPVerification

from .serializers import (
    GoogleAuthSerializer,
    PhoneOTPRequestSerializer,
    PhoneOTPVerifySerializer,
    UserSerializer,
)

from .services import (
    otp_service,
    auth_service,
)

User = get_user_model()


class PhoneOTPRequestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        self.otp_service_instance = otp_service.OTPService()
        
        serializer = PhoneOTPRequestSerializer(
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data["phone"]
        purpose = serializer.validated_data["purpose"]

        otp_record, otp_code = self.otp_service_instance.create_otp(
            phone,
            purpose,
        )

        return ApiResponse.success(
            message=f"A verification code has been sent. {otp_code}",
            data={"expires_in": 300},
        )


class PhoneOTPVerifyView(APIView):
    permission_classes = [AllowAny]
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.auth_service_instance = auth_service.AuthService()
        
    def post(self, request):
        serializer = PhoneOTPVerifySerializer(
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data["phone"]
        otp_code = serializer.validated_data["code"]
        purpose = serializer.validated_data["purpose"]

        otp_record = (
            OTPVerification.objects.filter(
                phone=phone,
                purpose=purpose,
                verified_at__isnull=True,
            )
            .order_by("-created_at")
            .first()
        )

        if not otp_record:
            return ApiResponse.error(
                message="No valid OTP request was found.",
            )

        result = self.otp_service_instance.verify_otp(otp_record, otp_code)

        if result == self.otp_service_instance.OTPVerificationResult.ALREADY_USED:
            return ApiResponse.error(
                message="OTP has already been used.",
            )

        if result == self.otp_service_instance.OTPVerificationResult.EXPIRED:
            return ApiResponse.error(
                message="OTP has expired.",
            )

        if result == self.otp_service_instance.OTPVerificationResult.MAX_ATTEMPTS:
            return ApiResponse.error(
                message="Maximum OTP attempts exceeded.",
            )

        if result == self.otp_service_instance.OTPVerificationResult.INVALID:
            return ApiResponse.error(
                message="Invalid OTP.",
            )

        if purpose == OTPVerification.Purpose.PHONE_LINK:

            return self._link_phone(
                request,
                phone,
            )

        return self._authenticate_phone(
            phone,
        )

    def _authenticate_phone(self, phone):
        try:
            user, is_new_user = self.auth_service_instance.authenticate_phone(phone)

        except ValueError as exc:
            return ApiResponse.error(
                message=str(exc),
                status_code=status.HTTP_403_FORBIDDEN,
            )

        tokens = self.auth_service_instance.create_tokens_for_user(user)

        return ApiResponse.success(
            message=(
                "Account created successfully."
                if is_new_user
                else "Login successful."
            ),
            data={
                "is_new_user": is_new_user,
                "user": UserSerializer(user).data,
                "tokens": tokens,
            },
            status_code=(
                status.HTTP_201_CREATED if is_new_user else status.HTTP_200_OK
            ),
        )

    def _link_phone(self, request, phone):

        if not request.user.is_authenticated:
            return ApiResponse.error(
                message="Authentication is required.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        try:

            user = self.auth_service_instance.link_phone(
                request.user,
                phone,
            )

        except ValueError as exc:
            return ApiResponse.error(
                message=str(exc),
                status_code=status.HTTP_409_CONFLICT,
            )

        return ApiResponse.success(
            message="Phone number linked successfully.",
            data=UserSerializer(user).data,
            status_code=status.HTTP_200_OK,
        )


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
                google_token,
                google_requests.Request(),
                config("GOOGLE_CLIENT_ID"),
            )

        except ValueError:
            return ApiResponse.error(
                message="Invalid Google token.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        google_id = google_data.get("sub")

        email = google_data.get("email")

        email_verified = google_data.get(
            "email_verified",
            False,
        )

        if not google_id:
            return ApiResponse.error(
                message="Google ID is missing.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if not email:
            return ApiResponse.error(
                message="Google account email is missing.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if not email_verified:
            return ApiResponse.error(
                message="Google email is not verified.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        email = email.lower()
        user = User.objects.filter(google_id=google_id).first()

        if user:
            if not user.is_active:
                return ApiResponse.error(
                    message="This account is inactive.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )

            user.is_verified = True

            user.save(
                update_fields=[
                    "is_verified",
                    "updated_at",
                ]
            )

            tokens = self.auth_service_instance.create_tokens_for_user(user)

            return ApiResponse.success(
                message="Login Successful",
                data={
                    "is_new_user": False,
                    "user": UserSerializer(user).data,
                    "tokens": tokens,
                },
                status_code=status.HTTP_200_OK,
            )

        existing_email_user = User.objects.filter(email=email).first()

        if existing_email_user:
            return ApiResponse.error(
                message="An account with this email already exists. Please log in using your existing account.",
                status_code=status.HTTP_409_CONFLICT,
            )

        user = User.objects.create(
            email=email,
            google_id=google_id,
            is_active=True,
            is_verified=True,
        )
        user.set_unusable_password()

        tokens = self.auth_service_instance.create_tokens_for_user(user)

        return ApiResponse.success(
                message="Account created successfully.",
                data={
                "is_new_user": True,
                "user": UserSerializer(user).data,
                "tokens": tokens,
            },
            status_code=status.HTTP_201_CREATED,
        )


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return ApiResponse.success(
            message="Current user retrieved successfully.",
            data=UserSerializer(request.user).data,
            status_code=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")

        if not refresh_token:

            return ApiResponse.error(
                message="Refresh token is required.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        try:
            token = RefreshToken(refresh_token)
            token.blacklist()

        except TokenError:
            return ApiResponse.error(
                message="Invalid or expired refresh token.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        return ApiResponse.success(
            message="Logout successful.",
            status_code=status.HTTP_200_OK,
        )
