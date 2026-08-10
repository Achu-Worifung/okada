"""Request/response schemas for rider disputes."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.enums import (
    DISPUTE_CLOSED_STATUSES,
    DisputeOutcome,
    DisputeReason,
    DisputeStatus,
)


class DisputeCreate(BaseModel):
    """A sender opening a dispute about one of their delivered orders."""

    delivery_id: uuid.UUID
    reason: DisputeReason
    description: str = Field(min_length=1, max_length=2000)


class DisputeRead(BaseModel):
    """A dispute as its author (the sender) sees it."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    delivery_id: uuid.UUID
    rider_id: uuid.UUID
    reason: DisputeReason
    description: str
    status: DisputeStatus
    outcome: DisputeOutcome | None
    resolution_note: str | None
    created_at: datetime
    resolved_at: datetime | None


class AdminDisputeRead(DisputeRead):
    """A dispute with the parties and order context an operator triages against."""

    sender_id: uuid.UUID
    sender_name: str | None
    sender_phone: str | None
    rider_name: str | None
    rider_phone: str | None
    # Whether the rider is currently banned — lets the console show the outcome
    # inline without a second lookup.
    rider_banned: bool

    # A little order context so the operator doesn't have to open the order tab.
    pickup_address: str
    dropoff_address: str
    delivery_status: str
    total_fare: float


class AdminDisputePage(BaseModel):
    """A page of disputes, with the unfiltered total for pagination."""

    total: int
    # How many are still awaiting operator action (open or under review) across
    # the whole platform — drives the console's "disputes to review" badge.
    open_total: int
    items: list[AdminDisputeRead]


class DisputeResolve(BaseModel):
    """An operator closing (or advancing) a dispute.

    ``status`` must be a triage/close state (under_review, resolved, dismissed).
    Set ``ban_rider`` to also ban the subject rider as part of resolving — the
    common "this complaint is valid, remove them" action in one step.

    ``outcome`` decides the money, and closing a dispute always decides it: the
    rider's fare has been frozen since the case was filed and something has to
    unfreeze it. Resolving therefore requires an explicit choice, because
    RESOLVED on its own covers both "banned them, refund the sender" and "had a
    word, the fare stands" and a hold cannot be released on a guess. Dismissing
    needs no choice — no fault found means the fare was always the rider's.
    """

    status: DisputeStatus = DisputeStatus.RESOLVED
    outcome: DisputeOutcome | None = None
    note: str | None = Field(default=None, max_length=500)
    ban_rider: bool = False
    ban_reason: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def _outcome_matches_status(self) -> DisputeResolve:
        if self.status is DisputeStatus.RESOLVED and self.outcome is None:
            raise ValueError(
                "Resolving a dispute needs an outcome: release_to_rider or "
                "refund_sender."
            )
        if self.status not in DISPUTE_CLOSED_STATUSES and self.outcome is not None:
            raise ValueError("Only a closed dispute has an outcome.")
        return self
