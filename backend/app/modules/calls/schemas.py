"""Request/response schemas for in-trip masked calling."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

# Who the caller wants to reach. The allowed pairings (rider↔sender,
# rider↔recipient) are enforced in the service, not here.
CallTarget = Literal["sender", "rider", "recipient"]


class CallRequest(BaseModel):
    """Ask to open (or reuse) a masked bridge to another trip participant."""

    target: CallTarget
    # For a multi-drop delivery, which drop's recipient to reach. Ignored unless
    # target is 'recipient'; defaults to the final destination's recipient.
    stop_id: uuid.UUID | None = None


class CallConnection(BaseModel):
    """What the client needs to place the masked call: the number to dial.

    The counterpart's real number is never included — only the masked
    ``dial_number`` and a display label the caller already knows.
    """

    session_id: uuid.UUID
    target: CallTarget
    target_label: str
    dial_number: str


class CallEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    from_role: str | None
    to_role: str | None
    status: str
    duration_s: int | None
    created_at: datetime


class CallSessionRead(BaseModel):
    """A session in the dispute log — masked numbers only, never real ones."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    party_a_role: str
    party_b_role: str
    status: str
    created_at: datetime
    ended_at: datetime | None
    events: list[CallEventRead] = []
