"""Telling a seller a new order came in.

A seller works a web dashboard, not the mobile app, so they hold no push
tokens — email and SMS are how a fresh order reaches them. Both are best-effort:
a provider failure here must never break the customer's checkout, which has
already taken their money. Mirrors ``deliveries.proof.notify_recipients``.
"""
from __future__ import annotations

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.modules.email import templates
from app.modules.orders.models import Order
from app.providers.email.base import EmailSender
from app.providers.sms.base import SmsSender

logger = get_logger(__name__)


class SellerNotifier:
    def __init__(
        self,
        *,
        email: EmailSender | None = None,
        sms: SmsSender | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._email = email
        self._sms = sms
        self._settings = settings or get_settings()

    async def notify_new_order(
        self, *, email: str, phone: str | None, order: Order
    ) -> None:
        if self._email is not None:
            message = templates.seller_new_order(
                to=email,
                store_name=order.store_name,
                lines=[(line.name, line.quantity) for line in order.items],
                total=order.total,
                dropoff_address=order.dropoff_address,
                console_url=f"{self._settings.web_base_url.rstrip('/')}/seller/",
            )
            try:
                await self._email.send(message)
            except Exception as exc:  # noqa: BLE001 - best-effort, never fatal
                logger.warning("seller_order_email_failed", error=str(exc))
        if self._sms is not None and phone:
            text = (
                f"OkadaDrop: new order for {order.store_name} — "
                f"GH₵ {order.total:.2f}. Open your dashboard to accept."
            )
            try:
                await self._sms.send(phone, text)
            except Exception as exc:  # noqa: BLE001 - best-effort, never fatal
                logger.warning("seller_order_sms_failed", error=str(exc))
