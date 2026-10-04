import secrets
from django.utils import timezone

from apps.accounts.models import OTPVerification
from datetime import timedelta
from django.contrib.auth.hashers import (
    check_password,
    make_password,
)
from enum import Enum

# OTP CONFIGURATION
OTP_LENGTH = 6
OTP_EXPIRY_MINUTES = 5
MAX_OTP_ATTEMPTS = 5


class OTPVerificationResult(Enum):
    SUCCESS = "success"
    ALREADY_USED = "already_used"
    EXPIRED = "expired"
    MAX_ATTEMPTS = "max_attempts"
    INVALID = "invalid"


class OTPService:
    def __init__(self, phone, purpose):
        self.phone = phone
        self.purpose = purpose

    def generate_otp(self):
        return "".join(str(secrets.randbelow(10)) for _ in range(OTP_LENGTH))

    # OTP CREATION
    def _invalidate_previous_otps(self):
        OTPVerification.objects.filter(
            phone=self.phone,
            purpose=self.purpose,
            verified_at__isnull=True,
        ).update(expires_at=timezone.now())

    def create_otp(self):

        self._invalidate_previous_otps()

        otp_code = self.generate_otp()
        otp_record = OTPVerification.objects.create(
            phone=self.phone,
            code_hash=make_password(otp_code),
            purpose=self.purpose,
            expires_at=(timezone.now() + timedelta(minutes=OTP_EXPIRY_MINUTES)),
        )

        return otp_record, otp_code

    # OTP VERIFICATION
    def verify_otp(self, otp_record, otp_code):

        if otp_record.verified_at:
            return OTPVerificationResult.ALREADY_USED

        if otp_record.expires_at <= timezone.now():
            return OTPVerificationResult.EXPIRED

        if otp_record.attempts >= MAX_OTP_ATTEMPTS:
            return OTPVerificationResult.MAX_ATTEMPTS

        otp_record.attempts += 1

        valid = check_password(
            otp_code,
            otp_record.code_hash,
        )

        if valid:
            otp_record.verified_at = timezone.now()

        otp_record.save(
            update_fields=[
                "attempts",
                "verified_at",
            ]
        )

        if valid:
            return OTPVerificationResult.SUCCESS

        return OTPVerificationResult.INVALID
