from app.core.config import settings
from app.services.payment_providers.base import PaymentProvider
from app.services.payment_providers.razorpay_provider import RazorpayPaymentProvider


def get_payment_provider() -> PaymentProvider:
    """FastAPI dependency returning the configured payment gateway provider."""
    return RazorpayPaymentProvider.from_settings(settings)


__all__ = ["PaymentProvider", "RazorpayPaymentProvider", "get_payment_provider"]
