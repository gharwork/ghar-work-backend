from django.contrib.auth import get_user_model

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from decouple import config

from rest_framework import status

from rest_framework.permissions import (
    AllowAny,
    IsAuthenticated,
)

from rest_framework.response import Response

from rest_framework.views import APIView

from rest_framework_simplejwt.exceptions import (
    TokenError,
)

from rest_framework_simplejwt.tokens import (
    RefreshToken,
)

from .models import OTPVerification

from .serializers import (
    GoogleAuthSerializer,
    PhoneOTPRequestSerializer,
    PhoneOTPVerifySerializer,
    UserSerializer,
)

from .services import (
    authenticate_phone,
    create_otp,
    create_tokens_for_user,
    link_phone,
    verify_otp,
)


User = get_user_model()


class PhoneOTPRequestView(APIView):

    permission_classes = [AllowAny]

    def post(self, request):

        serializer = PhoneOTPRequestSerializer(
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(
            raise_exception=True
        )

        phone = serializer.validated_data["phone"]

        purpose = serializer.validated_data["purpose"]

        otp, code = create_otp(
            phone,
            purpose,
        )

        # DEVELOPMENT ONLY
        print(
            f"[GharWork OTP] "
            f"phone={phone} "
            f"code={code} "
            f"expires_at={otp.expires_at}"
        )

        return Response(
            {
                "message": (
                    "A verification code has been sent."
                ),
                "expires_in": 300,
            },
            status=status.HTTP_200_OK,
        )


class PhoneOTPVerifyView(APIView):

    permission_classes = [AllowAny]

    def post(self, request):

        serializer = PhoneOTPVerifySerializer(
            data=request.data,
            context={
                "request": request,
            },
        )

        serializer.is_valid(
            raise_exception=True
        )

        phone = serializer.validated_data["phone"]

        code = serializer.validated_data["code"]

        purpose = serializer.validated_data["purpose"]

        otp = (
            OTPVerification.objects
            .filter(
                phone=phone,
                purpose=purpose,
                verified_at__isnull=True,
            )
            .order_by("-created_at")
            .first()
        )

        if not otp:

            return Response(
                {
                    "detail": (
                        "No valid OTP request was found."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        valid, error = verify_otp(
            otp,
            code,
        )

        if not valid:

            return Response(
                {
                    "detail": error,
                },
                status=status.HTTP_400_BAD_REQUEST,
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

            user, is_new_user = authenticate_phone(
                phone
            )

        except ValueError as exc:

            return Response(
                {
                    "detail": str(exc),
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        tokens = create_tokens_for_user(
            user
        )

        return Response(
            {
                "message": (
                    "Account created successfully."
                    if is_new_user
                    else "Login successful."
                ),

                "is_new_user": is_new_user,

                "user": UserSerializer(
                    user
                ).data,

                "tokens": tokens,
            },

            status=(
                status.HTTP_201_CREATED
                if is_new_user
                else status.HTTP_200_OK
            ),
        )

    def _link_phone(self, request, phone):

        if not request.user.is_authenticated:

            return Response(
                {
                    "detail": (
                        "Authentication is required."
                    )
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:

            user = link_phone(
                request.user,
                phone,
            )

        except ValueError as exc:

            return Response(
                {
                    "detail": str(exc),
                },
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            {
                "message": (
                    "Phone number linked successfully."
                ),

                "user": UserSerializer(
                    user
                ).data,
            },

            status=status.HTTP_200_OK,
        )


class GoogleAuthView(APIView):

    permission_classes = [AllowAny]

    def post(self, request):

        serializer = GoogleAuthSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        google_token = (
            serializer.validated_data["id_token"]
        )

        try:

            google_data = (
                id_token.verify_oauth2_token(
                    google_token,
                    google_requests.Request(),
                    config("GOOGLE_CLIENT_ID"),
                )
            )

        except ValueError:

            return Response(
                {
                    "detail": (
                        "Invalid Google authentication token."
                    )
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        google_id = google_data.get("sub")

        email = google_data.get("email")

        email_verified = google_data.get(
            "email_verified",
            False,
        )

        if not google_id:

            return Response(
                {
                    "detail": (
                        "Google account identifier "
                        "is missing."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not email:

            return Response(
                {
                    "detail": (
                        "Google account email "
                        "is missing."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not email_verified:

            return Response(
                {
                    "detail": (
                        "Google email is not verified."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = email.lower()

        user = User.objects.filter(
            google_id=google_id
        ).first()

        if user:

            if not user.is_active:

                return Response(
                    {
                        "detail": (
                            "This account is inactive."
                        )
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

            user.is_verified = True

            user.save(
                update_fields=[
                    "is_verified",
                    "updated_at",
                ]
            )

            tokens = create_tokens_for_user(
                user
            )

            return Response(
                {
                    "message": "Login successful.",
                    "is_new_user": False,
                    "user": UserSerializer(
                        user
                    ).data,
                    "tokens": tokens,
                },
                status=status.HTTP_200_OK,
            )

        existing_email_user = User.objects.filter(
            email=email
        ).first()

        if existing_email_user:

            return Response(
                {
                    "detail": (
                        "An account already exists "
                        "with this email. "
                        "Please authenticate using "
                        "the existing method and link "
                        "Google from account settings."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

        user = User.objects.create(
            email=email,
            google_id=google_id,
            is_active=True,
            is_verified=True,
        )

        tokens = create_tokens_for_user(
            user
        )

        return Response(
            {
                "message": (
                    "Account created successfully."
                ),
                "is_new_user": True,
                "user": UserSerializer(
                    user
                ).data,
                "tokens": tokens,
            },
            status=status.HTTP_201_CREATED,
        )


class CurrentUserView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        return Response(
            UserSerializer(
                request.user
            ).data,
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):

        refresh_token = request.data.get(
            "refresh"
        )

        if not refresh_token:

            return Response(
                {
                    "refresh": (
                        "Refresh token is required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:

            token = RefreshToken(
                refresh_token
            )

            token.blacklist()

        except TokenError:

            return Response(
                {
                    "detail": (
                        "Invalid or expired refresh token."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "message": "Logout successful."
            },
            status=status.HTTP_200_OK,
        )