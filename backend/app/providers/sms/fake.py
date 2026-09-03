"""Development/test SMS verifier — accepts a single fixed code, sends nothing."""
from __future__ import annotations

from app.core.logging import get_logger

logger = get_logger(__name__)

DEV_CODE = "000000"


class FakeSmsVerifier:
    """No-network verifier. Any phone is "verified" by the dev code ``000000``."""

    async def send_code(self, phone: str) -> None:
        logger.info("fake_sms_send", phone=phone, dev_code=DEV_CODE)

    async def check_code(self, phone: str, code: str) -> bool:
        return code == DEV_CODE


class FakeSmsSender:
    """No-network sender. Logs the message so dev can read delivery codes."""

    async def send(
        self, phone: str, message: str, *, essential: bool = True
    ) -> None:
        logger.info("fake_sms_message", phone=phone, message=message)
