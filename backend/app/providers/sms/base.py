"""SMS one-time-password verification provider interface."""
from __future__ import annotations

from typing import Protocol


class SmsVerifier(Protocol):
    """Sends and checks phone-number verification codes.

    Implementations must be side-effect free on construction so they can be
    swapped (real vs. fake) purely by configuration.
    """

    async def send_code(self, phone: str) -> None:
        """Send a verification code to ``phone`` (E.164)."""
        ...

    async def check_code(self, phone: str, code: str) -> bool:
        """Return True if ``code`` is the valid current code for ``phone``."""
        ...
