"""Shopnoltd-branded adapter for the self-hosted Profess0rPay API.

The customer-facing provider identity is Shopnoltd Pay. The external service is
kept behind this adapter; provider credentials and webhook signing secrets are
read only from the payment-service environment.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.providers.base import BaseProvider


class ShopnoltdPayProvider(BaseProvider):
    display_name = "Shopnoltd Pay"

    def __init__(self):
        super().__init__("shopnoltd_pay")
        self.base_url = settings.profess0rpay_api_url.rstrip("/")
        self.enabled = bool(
            self.base_url
            and settings.profess0rpay_api_key
            and settings.profess0rpay_webhook_secret
        )
        if self.enabled:
            try:
                self._url("/api/verify-payment")
            except RuntimeError:
                self.enabled = False

    def _url(self, path: str) -> str:
        if not self.base_url:
            raise RuntimeError("Shopnoltd Pay is not configured")
        try:
            parsed = urlparse(self.base_url)
            hostname = (parsed.hostname or "").lower()
            port = parsed.port
        except ValueError as exc:
            raise RuntimeError(
                "Shopnoltd Pay URL must be an HTTPS origin on a Shopnoltd-owned subdomain"
            ) from exc
        owned_host = hostname == "shopnoltd.dpdns.org" or hostname.endswith(".shopnoltd.dpdns.org")
        if (
            parsed.scheme != "https"
            or not owned_host
            or parsed.username
            or parsed.password
            or port is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise RuntimeError("Shopnoltd Pay URL must be an HTTPS origin on a Shopnoltd-owned subdomain")
        return f"{self.base_url}{path}"

    def _headers(self) -> dict:
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.profess0rpay_api_key}",
        }

    async def create_deposit(self, tx, return_url=None, **kwargs):
        if not self.enabled:
            raise RuntimeError("Shopnoltd Pay is not configured")
        if tx.currency.upper() != "BDT":
            raise ValueError("Shopnoltd Pay currently supports BDT only")
        reference = str(tx.id)
        payload = {
            "full_name": kwargs.get("customer_name") or "Shopnoltd Customer",
            "email_address": kwargs.get("customer_email"),
            "mobile_number": kwargs.get("customer_phone"),
            "amount": float(Decimal(str(tx.amount))),
            "currency": "BDT",
            "return_url": return_url or f"{settings.customer_return_url_base}/checkout/complete?ref={reference}",
            "webhook_url": settings.profess0rpay_webhook_url,
            "metadata": {
                "shopnoltd_transaction_id": reference,
                "shopnoltd_tenant_id": str(tx.tenant_id),
                "shopnoltd_user_id": str(tx.user_id),
            },
        }
        payload = {key: value for key, value in payload.items() if value is not None}
        async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
            response = await client.post(
                self._url("/api/create-payment"),
                headers=self._headers(),
                json=payload,
            )
            response.raise_for_status()
            body = response.json()
        if body.get("status") is not True:
            raise RuntimeError("Shopnoltd Pay did not create the payment")
        external_id = body.get("pp_id")
        checkout_url = body.get("checkout_url") or body.get("pp_url")
        if not external_id or not checkout_url:
            raise RuntimeError("Shopnoltd Pay returned an incomplete checkout response")
        checkout = urlparse(str(checkout_url))
        base = urlparse(self.base_url)
        if (
            checkout.scheme != "https"
            or checkout.hostname != base.hostname
            or checkout.port is not None
            or checkout.username
            or checkout.password
            or checkout.fragment
        ):
            raise RuntimeError("Shopnoltd Pay returned an untrusted checkout URL")
        return {
            "external_id": str(external_id),
            "status": "pending",
            "redirect_url": str(checkout_url),
            "approval_url": str(checkout_url),
            "is_demo": False,
        }

    async def create_withdrawal(self, tx, **kwargs):
        raise NotImplementedError("Shopnoltd Pay adapter supports hosted deposits only")

    async def _verify_payment(self, external_id: str) -> dict:
        if not self.enabled:
            raise RuntimeError("Shopnoltd Pay is not configured")
        async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
            response = await client.post(
                self._url("/api/verify-payment"),
                headers=self._headers(),
                json={"pp_id": external_id},
            )
            response.raise_for_status()
            result = response.json()
        if not isinstance(result, dict):
            raise RuntimeError("Shopnoltd Pay returned an invalid verification response")
        return result

    async def verify_webhook(self, request_body: bytes, headers: dict) -> dict:
        secret = settings.profess0rpay_webhook_secret
        timestamp = headers.get("x-pp-timestamp") or headers.get("X-PP-Timestamp")
        signature = headers.get("x-pp-signature") or headers.get("X-PP-Signature")
        if not secret or not timestamp or not signature or not str(timestamp).isdigit():
            raise ValueError("missing Shopnoltd Pay webhook signature")
        if abs(int(time.time()) - int(timestamp)) > settings.profess0rpay_webhook_tolerance_seconds:
            raise ValueError("stale Shopnoltd Pay webhook")
        digest = hmac.new(
            secret.encode(),
            str(timestamp).encode() + b"." + request_body,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(str(signature), f"sha256={digest}"):
            raise ValueError("invalid Shopnoltd Pay webhook signature")
        try:
            payload = json.loads(request_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid Shopnoltd Pay webhook payload") from exc
        if not isinstance(payload, dict):
            raise ValueError("invalid Shopnoltd Pay webhook payload")
        external_id = str(payload.get("pp_id") or "").strip()
        if not external_id:
            raise ValueError("Shopnoltd Pay webhook is missing pp_id")

        verified = await self._verify_payment(external_id)
        verified_id = str(verified.get("pp_id") or "").strip()
        if verified_id != external_id:
            raise ValueError("Shopnoltd Pay verification returned a different payment ID")

        status = str(verified.get("status") or "").upper()
        if status == "COMPLETED":
            status = "COMPLETED"
        elif status in {"FAILED", "EXPIRED", "CANCELLED", "CANCELED"}:
            status = "FAILED" if status in {"FAILED", "EXPIRED"} else "CANCELLED"
        else:
            status = "PENDING"

        amount = verified.get("amount")
        currency = str(verified.get("currency") or "").upper()
        if status == "COMPLETED":
            try:
                verified_amount = Decimal(str(amount)) if amount is not None else Decimal("NaN")
                if not verified_amount.is_finite() or verified_amount <= 0:
                    raise ValueError("invalid verified payment amount")
            except InvalidOperation as exc:
                raise ValueError("invalid verified payment amount") from exc
            if currency != "BDT":
                raise ValueError("verified Shopnoltd Pay currency is not supported")
        return {
            "event_id": f"shopnoltd-pay:{external_id}:{status}",
            "external_id": external_id,
            "status": status,
            "amount": amount,
            "currency": currency,
            "data": {
                "pp_id": external_id,
                "amount": amount,
                "currency": currency,
                "status": status,
                "transaction_id": verified.get("transaction_id"),
                "metadata": verified.get("metadata") or {},
            },
        }

    async def get_status(self, external_id: str) -> str:
        result = await self._verify_payment(external_id)
        return str(result.get("status") or "unknown").upper()
