"""The call-teardown seam.

The delivery service depends on this tiny protocol, not on the calls module, so
it can deactivate a trip's masked numbers the moment the trip reaches a terminal
state — without a circular dependency. In production it's the
:class:`~app.modules.calls.service.CallService`; when telephony isn't wired (and
in most tests) it's :class:`NullCallTeardown`. Teardown is always best-effort: a
provider hiccup must never block a delivery from completing or cancelling.
"""
from __future__ import annotations

import uuid
from typing import Protocol


class CallTeardown(Protocol):
    async def end_delivery_calls(self, delivery_id: uuid.UUID) -> None:
        """Close every active masked session for a delivery. Idempotent."""
        ...


class NullCallTeardown:
    """No-op teardown used when masked calling isn't configured."""

    async def end_delivery_calls(self, delivery_id: uuid.UUID) -> None:
        return None
