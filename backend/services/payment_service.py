"""Payment service for generating Razorpay payment links."""

import logging
from typing import Any

import razorpay

from backend.config.settings import get_settings

logger = logging.getLogger(__name__)


class PaymentService:
    """Service to interact with the Razorpay API."""

    def __init__(self) -> None:
        self._settings = get_settings()
        if self._settings.razorpay_key_id and self._settings.razorpay_key_secret:
            self._client = razorpay.Client(auth=(self._settings.razorpay_key_id, self._settings.razorpay_key_secret))
        else:
            self._client = None
            logger.warning("Razorpay credentials are not configured.")

    def generate_payment_link(self, amount_inr: float, reference_id: str, description: str, customer_phone: str) -> str:
        """Create a payment link and return the short URL."""
        if not self._client:
            raise RuntimeError("Razorpay client is not initialized")

        # Razorpay accepts amounts in paise (1 INR = 100 paise)
        amount_paise = int(amount_inr * 100)

        # Phone number must include country code for Razorpay (assume India +91 if not specified)
        if not customer_phone.startswith("+"):
            if len(customer_phone) == 10:
                customer_phone = f"+91{customer_phone}"
            elif len(customer_phone) == 12 and customer_phone.startswith("91"):
                customer_phone = f"+{customer_phone}"

        payload: dict[str, Any] = {
            "amount": amount_paise,
            "currency": "INR",
            "accept_partial": False,
            "description": description[:2048],
            "customer": {
                "contact": customer_phone
            },
            "notify": {
                "sms": False,
                "email": False
            },
            "reminder_enable": False,
            "reference_id": reference_id
        }

        try:
            payment_link = self._client.payment_link.create(payload)
            return payment_link["short_url"]
        except Exception as e:
            logger.error("Failed to generate Razorpay payment link: %s", str(e), exc_info=True)
            raise
