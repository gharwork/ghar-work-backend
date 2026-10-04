from rest_framework.permissions import AllowAny
from rest_framework.views import APIView
from rest_framework import status

from apps.common.api_response_builder import ApiResponse

from ..models import OTPVerification
from ..serializers import PhoneOTPRequestSerializer, PhoneOTPVerifySerializer, UserSerializer
from ..services import otp_service, auth_service


class PhoneOTPRequestView(APIView):
    permission_classes = [AllowAny]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.otp_service_instance = otp_service.OTPService()

    def post(self, request):
        serializer = PhoneOTPRequestSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data["phone"]
        purpose = serializer.validated_data["purpose"]

        otp_record, otp_code = self.otp_service_instance.create_otp(phone, purpose)

        return ApiResponse.success(
            message=f"A verification code has been sent. {otp_code}",
            data={"expires_in": 300},
        )


class PhoneOTPVerifyView(APIView):
    permission_classes = [AllowAny]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.auth_service_instance = auth_service.AuthService()
        self.otp_service_instance = otp_service.OTPService()   # FIX: was missing, caused AttributeError

    def post(self, request):
        serializer = PhoneOTPVerifySerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        phone = serializer.validated_data["phone"]
        otp_code = serializer.validated_data["code"]
        purpose = serializer.validated_data["purpose"]

        otp_record = (
            OTPVerification.objects.filter(phone=phone, purpose=purpose, verified_at__isnull=True)
            .order_by("-created_at")
            .first()
        )

        if not otp_record:
            return ApiResponse.error(message="No valid OTP request was found.")

        result = self.otp_service_instance.verify_otp(otp_record, otp_code)

        if result == self.otp_service_instance.OTPVerificationResult.ALREADY_USED:
            return ApiResponse.error(message="OTP has already been used.")

        if result == self.otp_service_instance.OTPVerificationResult.EXPIRED:
            return ApiResponse.error(message="OTP has expired.")

        if result == self.otp_service_instance.OTPVerificationResult.MAX_ATTEMPTS:
            return ApiResponse.error(message="Maximum OTP attempts exceeded.")

        if result == self.otp_service_instance.OTPVerificationResult.INVALID:
            return ApiResponse.error(message="Invalid OTP.")

        if purpose == OTPVerification.Purpose.PHONE_LINK:
            return self._link_phone(request, phone)

        return self._authenticate_phone(phone)

    def _authenticate_phone(self, phone):
        try:
            user, is_new_user = self.auth_service_instance.authenticate_phone(phone)
        except ValueError as exc:
            return ApiResponse.error(message=str(exc), status_code=status.HTTP_403_FORBIDDEN)

        tokens = self.auth_service_instance.create_tokens_for_user(user)

        return ApiResponse.success(
            message="Account created successfully." if is_new_user else "Login successful.",
            data={
                "is_new_user": is_new_user,
                "user": UserSerializer(user).data,
                "tokens": tokens,
            },
            status_code=status.HTTP_201_CREATED if is_new_user else status.HTTP_200_OK,
        )

    def _link_phone(self, request, phone):
        if not request.user.is_authenticated:
            return ApiResponse.error(message="Authentication is required.", status_code=status.HTTP_401_UNAUTHORIZED)

        try:
            user = self.auth_service_instance.link_phone(request.user, phone)
        except ValueError as exc:
            return ApiResponse.error(message=str(exc), status_code=status.HTTP_409_CONFLICT)

        return ApiResponse.success(
            message="Phone number linked successfully.",
            data=UserSerializer(user).data,
            status_code=status.HTTP_200_OK,
        )