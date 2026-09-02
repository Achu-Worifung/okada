"""Rider dispute ORM model — a sender's complaint about a delivery's rider."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped
from app.modules.enums import DisputeOutcome, DisputeReason, DisputeStatus


class RiderDispute(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One sender-filed complaint about the rider who handled a delivery.

    Both parties are pinned at filing time. ``rider_id`` is copied from the
    delivery's rider so the complaint survives the delivery later losing its
    rider link (``deliveries.rider_id`` is ``SET NULL`` on user delete), which is
    exactly the record an operator needs when deciding whether to ban them.
    """

    __tablename__ = "rider_disputes"

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("deliveries.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # The complainant (delivery sender) and the subject (delivery rider).
    sender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    rider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )

    reason: Mapped[DisputeReason] = mapped_column(
        str_enum(DisputeReason, "dispute_reason"), nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)

    status: Mapped[DisputeStatus] = mapped_column(
        str_enum(DisputeStatus, "dispute_status"),
        default=DisputeStatus.OPEN,
        index=True,
        nullable=False,
    )

    # Where the disputed fare goes. Null while the case is open; set when an
    # operator closes it. This is what the payout hold reads — ``status`` alone
    # can't say whose money it is, since RESOLVED covers banning a rider just as
    # much as refunding a sender.
    outcome: Mapped[DisputeOutcome | None] = mapped_column(
        str_enum(DisputeOutcome, "dispute_outcome"), index=True, nullable=True
    )

    # Set when an operator closes the dispute (resolved/dismissed).
    resolution_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # A short fingerprint of the admin key that closed it — never the key itself,
    # matching the settings audit log.
    resolved_by: Mapped[str | None] = mapped_column(String(16), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
