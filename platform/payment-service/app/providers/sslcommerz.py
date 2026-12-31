"""SSLCommerz — ported from billing-engine/app/gateways/sslcommerz_gateway.py
to payment-service's async BaseProvider interface.
"""

import uuid

import httpx
from app.core.config import settings
from app.providers.base import BaseProvider

API_URLS = {
    True: "https://sandbox.sslcommerz.com/gwprocess/v4/api.php",
    False: "https://securepay.sslcommerz.com/gwprocess/v4/api.php",
}
VALIDATE_URLS = {
    True: "https://sandbox.sslcommerz.com/validator/api/validationserverAPI.php",
    False: "https://securepay.sslcommerz.com/validator/api/validationserverAPI.php",
}


class SSLCommerzProvider(BaseProvider):
    def __init__(self):
        super().__init__("sslcommerz")
        self.sandbox = settings.sslcommerz_sandbox
        self.enabled = bool(settings.sslcommerz_store_id and settings.sslcommerz_store_password)

    async def create_deposit(self, tx, return_url=None, **kwargs):
        if not self.enabled:
            return {
                "external_id": f"demo_ssl_{uuid.uuid4().hex[:12]}",
                "redirect_url": None,
                "note": "SSLCommerz not configured (missing store id/password) - running in demo mode.",
            }
        reference = str(tx.id)
        payload = {
            "store_id": settings.sslcommerz_store_id,
            "store_passwd": settings.sslcommerz_store_password,
            "total_amount": f"{float(tx.amount):.2f}",
            "currency": tx.currency.upper(),
            "tran_id": reference,
            "success_url": return_url or f"{settings.customer_return_url_base}/checkout/complete?ref={reference}",
            "fail_url": f"{settings.customer_return_url_base}/checkout/complete?ref={reference}&status=failed",
            "cancel_url": f"{settings.customer_return_url_base}/checkout/complete?ref={reference}&status=cancelled",
            "ipn_url": settings.sslcommerz_ipn_url,
            "cus_name": kwargs.get("customer_name", "Shopnoltd Customer"),
            "cus_email": kwargs.get("customer_email") or "customer@example.com",
            "cus_add1": kwargs.get("customer_address") or "N/A",
            "cus_city": kwargs.get("customer_city") or "N/A",
            "cus_country": kwargs.get("customer_country") or "Bangladesh",
            "cus_phone": kwargs.get("customer_phone") or "01700000000",
            "shipping_method": "NO",
            "product_name": kwargs.get("product_name", "Shopnoltd Order"),
            "product_category": "General",
            "product_profile": "general",
        }
        async with httpx.AsyncClient() as c:
            resp = await c.post(API_URLS[self.sandbox], data=payload, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        if not data.get("GatewayPageURL"):
            raise RuntimeError("SSLCommerz did not return a payment page")
        return {
            "external_id": reference,
            "redirect_url": data.get("GatewayPageURL"),
            "raw": data,
        }

    async def create_withdrawal(self, tx, destination, **kwargs):
        raise NotImplementedError(
            "SSLCommerz payouts not supported via this API; use manual withdrawal with admin approval"
        )

    async def verify_webhook(self, request_body: bytes, headers: dict) -> dict:
        import urllib.parse
        event = dict(urllib.parse.parse_qsl(request_body.decode())) if request_body else {}
        val_id = event.get("val_id")
        if not val_id:
            raise RuntimeError("SSLCommerz callback is missing val_id")
        data = await self._validate(val_id)
        status = str(data.get("status") or "unknown")
        tran_id = str(data.get("tran_id") or "")
        if not tran_id or tran_id != event.get("tran_id"):
            raise ValueError("SSLCommerz validation does not match this transaction")
        return {
            "event_id": f"sslcommerz:{val_id}:{status}",
            "external_id": tran_id,
            "status": status,
            "amount": data.get("currency_amount") or data.get("amount"),
            "currency": data.get("currency_type") or data.get("currency"),
        }

    async def _validate(self, val_id: str) -> dict:
        async with httpx.AsyncClient() as c:
            r = await c.get(
                VALIDATE_URLS[self.sandbox],
                params={
                    "val_id": val_id,
                    "store_id": settings.sslcommerz_store_id,
                    "store_passwd": settings.sslcommerz_store_password,
                    "format": "json",
                },
                timeout=15,
            )
        r.raise_for_status()
        return r.json()

    async def get_status(self, external_id: str) -> str:
        # external_id here is SSLCommerz's val_id.
        return (await self._validate(external_id)).get("status", "unknown")
