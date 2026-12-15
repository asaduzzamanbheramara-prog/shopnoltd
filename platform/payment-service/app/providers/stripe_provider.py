from decimal import Decimal, ROUND_DOWN

import stripe
from app.core.config import settings
from app.providers.base import BaseProvider

stripe.api_key = settings.stripe_secret_key

ZERO_DECIMAL_CURRENCIES = {
    "BIF", "CLP", "DJF", "GNF", "JPY", "KMF", "KRW",
    "MGA", "PYG", "RWF", "UGX", "VND", "VUV", "XAF",
    "XOF", "XPF",
}


def to_minor_units(amount, currency: str) -> int:
    """Convert a major-unit amount to Stripe minor units for the currency."""
    scale = Decimal("1") if currency.upper() in ZERO_DECIMAL_CURRENCIES else Decimal("100")
    return int((Decimal(str(amount)) * scale).quantize(Decimal("1"), rounding=ROUND_DOWN))


class StripeProvider(BaseProvider):
    def __init__(self):
        super().__init__("stripe")
        # Checkout is enabled only when both creation and webhook verification are configured.
        self.enabled = bool(settings.stripe_secret_key and settings.stripe_webhook_secret)

    async def create_deposit(self, tx, return_url=None, **kwargs):
        if not self.enabled:
            raise RuntimeError("Stripe credentials are not configured")
        minor_units = to_minor_units(tx.amount, tx.currency)
        intent = stripe.PaymentIntent.create(
            amount=minor_units,
            currency=tx.currency.lower(),
            metadata={"tx_id": str(tx.id), "tenant_id": tx.tenant_id},
            automatic_payment_methods={"enabled": True},
            idempotency_key=kwargs.get("idempotency_key"),
        )
        return {
            "external_id": intent.id,
            "client_secret": intent.client_secret,
            "redirect_url": return_url,
        }

    async def create_withdrawal(self, tx, destination, **kwargs):
        if not self.enabled:
            raise RuntimeError("Stripe credentials are not configured")
        minor_units = to_minor_units(tx.amount, tx.currency)
        tr = stripe.Transfer.create(
            amount=minor_units,
            currency=tx.currency.lower(),
            destination=destination,
            idempotency_key=kwargs.get("idempotency_key"),
        )
        return {"external_id": tr.id, "status": tr.status}

    async def get_client_secret(self, external_id):
        """Recover a PaymentIntent client secret for its authenticated owner."""
        if not self.enabled:
            raise RuntimeError("Stripe credentials are not configured")
        intent = stripe.PaymentIntent.retrieve(external_id)
        return intent.client_secret

    async def verify_webhook(self, body, headers):
        event = stripe.Webhook.construct_event(
            body, headers.get("stripe-signature", ""), settings.stripe_webhook_secret
        )
        return event.to_dict()

    async def get_status(self, external_id):
        if not self.enabled:
            return "unavailable"
        intent = stripe.PaymentIntent.retrieve(external_id)
        return intent.status
