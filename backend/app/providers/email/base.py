"""Transactional email provider interface."""
from __future__ import annotations

from typing import Protocol


class EmailSender(Protocol):
    """Sends one transactional email (e.g. a seller's new-order alert).

    Implementations must be side-effect free on construction so they can be
    swapped (real vs. fake) purely by configuration, like the SMS providers.
    Sending is best-effort at the call site — a failure must never break the
    action that triggered the mail.
    """

    async def send(
        self, *, to: str, subject: str, body: str, html: str | None = None
    ) -> None:
        """Send ``body`` (plain text, optional ``html`` alternative) to ``to``."""
        ...
