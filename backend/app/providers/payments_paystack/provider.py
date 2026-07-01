"""Paystack Transactions implementation of :class:`PaystackProvider`.

Initializes a transaction (returning the hosted checkout ``authorization_url``)
and verifies its status against the Paystack REST API using a secret key.
"""
from __future__ import annotations

import uuid

import httpx

from app.core.exceptions import ProviderError
from app.core.logging import get_logger
from app.providers.payments_paystack.base import (
    PaystackCharge,
    PaystackProvider,
    PaystackStatus,
)

logger = get_logger(__name__)

_STATUS_MAP = {
    "success": PaystackStatus.SUCCESSFUL,
    "failed": PaystackStatus.FAILED,
    "abandoned": PaystackStatus.FAILED,
    "reversed": PaystackStatus.FAILED,
    "pending": PaystackStatus.PENDING,
    "ongoing": PaystackStatus.PENDING,
}


class PaystackTransactionsProvider(PaystackProvider):
    def __init__(self, secret_key: str, base_url: str, currency: str = "GHS") -> None:
        self._secret_key = secret_key
        self._base_url = base_url.rstrip("/")
        self._currency = currency

    async def initialize_payment(
        self, *, email: str, amount: float, reference: str
    ) -> PaystackCharge:
        ref = reference or str(uuid.uuid4())
        body = {
            "email": email,
            # Paystack expects the amount in the minor unit (pesewas for GHS).
            "amount": int(round(amount * 100)),
            "currency": self._currency,
            "reference": ref,
        }
        data = await self._post(f"{self._base_url}/transaction/initialize", json=body)
        return PaystackCharge(
            reference=data.get("reference", ref),
            status=PaystackStatus.PENDING,
            authorization_url=data.get("authorization_url"),
        )

    async def get_status(self, reference: str) -> PaystackStatus:
        data = await self._get(f"{self._base_url}/transaction/verify/{reference}")
        return _STATUS_MAP.get(data.get("status", "pending"), PaystackStatus.PENDING)

    @property
    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._secret_key}",
            "Content-Type": "application/json",
        }

    async def _post(self, url: str, *, json: dict | None = None) -> dict:
        return await self._request("POST", url, json=json)

    async def _get(self, url: str) -> dict:
        return await self._request("GET", url)

    async def _request(self, method: str, url: str, *, json=None) -> dict:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.request(method, url, json=json, headers=self._headers)
                response.raise_for_status()
                payload = response.json() if response.content else {}
        except httpx.HTTPError as exc:
            logger.error("paystack_error", url=url, error=str(exc))
            raise ProviderError("Paystack request failed.") from exc
        # Paystack wraps successful responses as {"status": true, "data": {...}}.
        if not payload.get("status", False):
            logger.error("paystack_rejected", url=url, message=payload.get("message"))
            raise ProviderError("Paystack request was rejected.")
        return payload.get("data", {})
