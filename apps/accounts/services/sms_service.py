import logging

import requests
from django.conf import settings

from .otp_service import OTP_EXPIRY_MINUTES

logger = logging.getLogger(__name__)


class SMSGatewayError(Exception):
    """The SMS could not be handed to the gateway."""


class SMSService:
    SEND_PATH = "/3rdparty/v1/message"
    TIMEOUT_SECONDS = 10

    def send_otp(self, phone, otp_code):
        message = (
            f"Your GharWork verification code is {otp_code}. "
            f"Valid for {OTP_EXPIRY_MINUTES} minutes. Do not share it with anyone."
        )
        self.send_sms(phone, message)

    def send_sms(self, phone, message):
        if settings.SMS_DEV_MODE:
            logger.info("Local test SMS delivery enabled.")
            return

        if not all((settings.SMS_GATEWAY_URL, settings.SMS_GATEWAY_USERNAME, settings.SMS_GATEWAY_PASSWORD)):
            logger.error("SMS gateway is not configured (URL or credentials missing).")
            raise SMSGatewayError("SMS gateway is not configured.")

        body = {"textMessage": {"text": message}, "phoneNumbers": [phone]}
        if settings.SMS_GATEWAY_SIM_NUMBER:
            try:
                body["simNumber"] = int(settings.SMS_GATEWAY_SIM_NUMBER)
            except ValueError:
                pass
        
        # Only route to phones the gateway has seen recently (0=no filtering)
        params = {}
        if settings.SMS_GATEWAY_ACTIVE_WITHIN_HOURS >0:
            params["deviceActiveWithin"] = settings.SMS_GATEWAY_ACTIVE_WITHIN_HOURS
            
        
        try:
            response = requests.post(
                f"{settings.SMS_GATEWAY_URL}{self.SEND_PATH}",
                json=body,
                params=params,
                auth=(settings.SMS_GATEWAY_USERNAME, settings.SMS_GATEWAY_PASSWORD),
                timeout=self.TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            logger.error("Could not reach the SMS gateway: %s", exc)
            raise SMSGatewayError("Could not reach the SMS gateway.") from exc

        if not 200 <= response.status_code < 300:
            # Don't log the message body: it contains the OTP.
            logger.error("SMS gateway rejected the request (%s).", response.status_code)
            raise SMSGatewayError(f"Gateway returned {response.status_code}.")