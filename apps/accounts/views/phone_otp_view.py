from django.conf import settings
from django.contrib.auth.models import update_last_login
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.api_response_builder import ApiResponse

from ..models import OTPVerification
from ..serializers import (
    PhoneOTPRequestSerializer,
    PhoneOTPVerifySerializer,
    UserSerializer,
)
from ..services.auth_service import AuthService
from ..services.otp_service import OTP_EXPIRY_MINUTES, OTPService, OTPVerificationResult
from ..services.sms_service import SMSGatewayError, SMSService


class PhoneOTPRequestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PhoneOTPRequestSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data["phone"]
        purpose = serializer.validated_data["purpose"]

        otp_service = OTPService(phone, purpose)
        wait = otp_service.seconds_until_resend_allowed()

        if wait > 0:
            return ApiResponse.error(
                message=f"Please wait {wait} seconds before requesting another code.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                data={"retry_after": wait},
            )

        otp_record, otp_code = otp_service.create_otp()

        try:
            SMSService().send_otp(phone, otp_code)
        except SMSGatewayError:
            otp_record.delete()  # the user never received this code, so don't keep it
            return ApiResponse.error(
                message="We could not send the verification code. Please try again.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        data = {"expires_in": OTP_EXPIRY_MINUTES * 60}
        if settings.SMS_DEV_MODE:
            data["dev_otp"] = otp_code  # dev only, never present when real SMS is on

        return ApiResponse.success(
            message=f"A verification code has been sent.", data=data
        )


class PhoneOTPVerifyView(APIView):
    permission_classes = [AllowAny]

    VERIFY_ERROR_MESSAGES = {
        OTPVerificationResult.ALREADY_USED: "OTP has already been used.",
        OTPVerificationResult.EXPIRED: "OTP has expired.",
        OTPVerificationResult.MAX_ATTEMPTS: "Maximum OTP attempts exceeded.",
        OTPVerificationResult.INVALID: "Invalid OTP.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.auth_service_instance = AuthService()

    def post(self, request):
        serializer = PhoneOTPVerifySerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data["phone"]
        otp_code = serializer.validated_data["code"]
        purpose = serializer.validated_data["purpose"]

        otp_record = (
            OTPVerification.objects.filter(
                phone=phone, purpose=purpose, verified_at__isnull=True
            )
            .order_by("-created_at")
            .first()
        )

        if not otp_record:
            return ApiResponse.error(message="No valid OTP request was found.")

        result = OTPService(phone, purpose).verify_otp(otp_record, otp_code)

        if result != OTPVerificationResult.SUCCESS:
            return ApiResponse.error(message=self.VERIFY_ERROR_MESSAGES[result])

        if purpose == OTPVerification.Purpose.PHONE_LINK:
            return self._link_phone(request, phone)

        return self._authenticate_phone(phone, request.data.get("role_key"))

    def _authenticate_phone(self, phone, role_key):
        try:
            user, is_new_user = self.auth_service_instance.authenticate_phone(phone, role_key)
        except ValueError as exc:
            return ApiResponse.error(
                message=str(exc), status_code=status.HTTP_403_FORBIDDEN
            )

        tokens = self.auth_service_instance.create_tokens_for_user(user)
        update_last_login(None, user)

        return ApiResponse.success(
            message=(
                "Account created successfully." if is_new_user else "Login successful."
            ),
            data={
                "is_new_user": is_new_user,
                "user": UserSerializer(user).data,
                "tokens": tokens,
            },
            status_code=status.HTTP_201_CREATED if is_new_user else status.HTTP_200_OK,
        )

    def _link_phone(self, request, phone):
        if not request.user.is_authenticated:
            return ApiResponse.error(
                message="Authentication is required.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            user = self.auth_service_instance.link_phone(request.user, phone)
        except ValueError as exc:
            return ApiResponse.error(
                message=str(exc), status_code=status.HTTP_409_CONFLICT
            )

        return ApiResponse.success(
            message="Phone number linked successfully.",
            data=UserSerializer(user).data,
            status_code=status.HTTP_200_OK,
        )
