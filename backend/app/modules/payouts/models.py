"""Payout ORM model — one record per rider withdrawal attempt."""
from __future__ import annotations

import uuid

from sqlalchemy import Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.modules.enums import PayoutStatus


class Payout(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "payouts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # SET NULL so deleting a payment method never erases the money trail.
    payment_method_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payment_methods.id", ondelete="SET NULL"), nullable=True
    )
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[PayoutStatus] = mapped_column(
        str_enum(PayoutStatus, "payout_status"),
        default=PayoutStatus.PENDING,
        nullable=False,
    )
    # Paystack transfer reference (we set it to str(payout.id)) — the webhook
    # reconciles transfer.* events through this column.
    provider_ref: Mapped[str | None] = mapped_column(
        String(120), index=True, nullable=True
    )
