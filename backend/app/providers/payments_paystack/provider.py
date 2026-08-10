"""Paystack REST implementations.

:class:`PaystackTransactionsProvider` collects money (hosted checkout or a
direct Mobile-Money debit); :class:`PaystackTransfersApiProvider` pays money
out (rider withdrawals). Both talk to the same API with the same secret key,
so the HTTP plumbing lives in a shared base class.
"""
from __future__ import annotations

import uuid
from urllib.parse import quote

import httpx

from app.core.exceptions import ProviderError
from app.core.logging import get_logger
from app.providers.payments_paystack.base import (
    PaystackCharge,
    PaystackProvider,
    PaystackRefund,
    PaystackStatus,
    PaystackTransfer,
    PaystackTransfersProvider,
    ResolvedMomoAccount,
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

# MomoProvider value → Paystack mobile-money channel code (charges).
_MOMO_CHANNEL = {"mtn": "mtn", "vodafone": "vod", "airteltigo": "atl"}
# MomoProvider value → Paystack transfer-recipient bank code (payouts).
_MOMO_BANK_CODE = {"mtn": "MTN", "vodafone": "VOD", "airteltigo": "ATL"}


def _local_msisdn(phone: str) -> str:
    """A Ghanaian number as an account number: ``0241112222``.

    Accounts are held under the local form, so a lookup keyed by the E.164 one
    fails to resolve a perfectly good wallet. That failure is the expensive
    direction — it would refuse an account that works — so the number is put
    into the shape the network files it under before asking.
    """
    digits = "".join(c for c in phone if c.isdigit())
    if digits.startswith("233"):
        digits = digits[3:]
    return digits if digits.startswith("0") else f"0{digits}"


class _PaystackHttp:
    def __init__(self, secret_key: str, base_url: str, currency: str = "GHS") -> None:
        self._secret_key = secret_key
        self._base_url = base_url.rstrip("/")
        self._currency = currency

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

    async def _get_optional(self, url: str) -> dict | None:
        """A GET where "no" is an answer rather than a failure.

        Paystack refuses a lookup it cannot satisfy with a 4xx, which
        :meth:`_request` cannot tell apart from the API being broken. For a
        lookup that difference is the whole point, so this returns ``None`` on a
        refusal and still raises on everything else.
        """
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.get(url, headers=self._headers)
        except httpx.HTTPError as exc:
            logger.error("paystack_error", url=url, error=str(exc))
            raise ProviderError("Paystack request failed.") from exc

        if response.is_client_error:
            return None
        if response.is_server_error:
            logger.error("paystack_error", url=url, status=response.status_code)
            raise ProviderError("Paystack request failed.")

        payload = response.json() if response.content else {}
        if not payload.get("status", False):
            return None
        return payload.get("data", {})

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


class PaystackTransactionsProvider(_PaystackHttp, PaystackProvider):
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

    async def charge_momo(
        self, *, email: str, amount: float, reference: str, phone: str, provider: str
    ) -> PaystackCharge:
        ref = reference or str(uuid.uuid4())
        body = {
            "email": email,
            "amount": int(round(amount * 100)),
            "currency": self._currency,
            "reference": ref,
            "mobile_money": {
                "phone": phone,
                "provider": _MOMO_CHANNEL.get(provider, provider),
            },
        }
        data = await self._post(f"{self._base_url}/charge", json=body)
        # Anything not terminal (pay_offline / send_otp / pending) settles later
        # via the charge.success webhook — same reconciliation as checkout.
        status = _STATUS_MAP.get(data.get("status", "pending"), PaystackStatus.PENDING)
        return PaystackCharge(reference=data.get("reference", ref), status=status)

    async def get_status(self, reference: str) -> PaystackStatus:
        data = await self._get(f"{self._base_url}/transaction/verify/{reference}")
        return _STATUS_MAP.get(data.get("status", "pending"), PaystackStatus.PENDING)

    async def resolve_momo_account(
        self, *, phone: str, provider: str
    ) -> ResolvedMomoAccount | None:
        # Ghanaian mobile money resolves through the same endpoint as a bank
        # account, with the network standing in for the bank.
        bank_code = _MOMO_BANK_CODE.get(provider, provider.upper())
        data = await self._get_optional(
            f"{self._base_url}/bank/resolve"
            f"?account_number={quote(_local_msisdn(phone))}"
            f"&bank_code={quote(bank_code)}"
        )
        if data is None:
            return None
        name = data.get("account_name")
        if not name:
            # Resolved, but the network returned no holder. Nothing to verify
            # the name against, so treat it as verified with what we were given.
            return ResolvedMomoAccount(account_name="")
        return ResolvedMomoAccount(account_name=name)

    async def refund(self, *, reference: str, amount: float) -> PaystackRefund:
        # `transaction` takes the original transaction's reference; amount is in
        # the minor unit like every other figure here. Paystack queues the refund
        # and settles it back to the payer's method over the following days, so a
        # non-terminal status is the normal, successful answer.
        body = {
            "transaction": reference,
            "amount": int(round(amount * 100)),
            "currency": self._currency,
        }
        data = await self._post(f"{self._base_url}/refund", json=body)
        return PaystackRefund(
            reference=data.get("transaction", {}).get("reference", reference)
            if isinstance(data.get("transaction"), dict)
            else reference,
            status=_STATUS_MAP.get(data.get("status", "pending"), PaystackStatus.PENDING),
        )


class PaystackTransfersApiProvider(_PaystackHttp, PaystackTransfersProvider):
    async def create_transfer(
        self,
        *,
        amount: float,
        reference: str,
        phone: str,
        provider: str,
        account_name: str,
        recipient_code: str | None,
    ) -> PaystackTransfer:
        if recipient_code is None:
            recipient = await self._post(
                f"{self._base_url}/transferrecipient",
                json={
                    "type": "mobile_money",
                    "name": account_name,
                    "account_number": phone,
                    "bank_code": _MOMO_BANK_CODE.get(provider, provider.upper()),
                    "currency": self._currency,
                },
            )
            recipient_code = recipient.get("recipient_code")
        data = await self._post(
            f"{self._base_url}/transfer",
            json={
                "source": "balance",
                "amount": int(round(amount * 100)),
                "recipient": recipient_code,
                "reference": reference,
                "reason": "OkadaDrop rider payout",
            },
        )
        # "otp" / "pending" / "queued" all mean not settled yet — the
        # transfer.success / transfer.failed webhook finishes the job.
        status = _STATUS_MAP.get(data.get("status", "pending"), PaystackStatus.PENDING)
        return PaystackTransfer(
            reference=data.get("reference", reference),
            status=status,
            recipient_code=recipient_code,
            transfer_code=data.get("transfer_code"),
        )
