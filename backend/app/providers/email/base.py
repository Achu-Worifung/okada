"""Transactional email provider interface.

The seam is deliberately narrow: one method that takes a fully rendered message.
*What* we say lives in :mod:`app.modules.email.templates`; this only carries it.
Implementations must be side-effect free on construction so they can be swapped
(real vs. fake) purely by configuration, like the SMS and maps providers.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class EmailMessage:
    """One rendered email, ready to hand to a provider.

    ``text`` is not optional. A transactional mail with no plain-text part is
    scored as spam by most filters, and it is the part that actually arrives on
    a cheap phone client — which is most of this audience.
    """

    to: str
    subject: str
    html: str
    text: str


class EmailSender(Protocol):
    async def send(self, message: EmailMessage) -> None:
        """Deliver ``message``. Raises :class:`~app.core.exceptions.ProviderError`
        when the provider refuses or is unreachable; callers decide whether that
        is fatal (an explicit "resend" is) or best-effort (signup is)."""
        ...
