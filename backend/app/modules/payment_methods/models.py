"""SavedPaymentMethod ORM model — a user's Mobile Money account.

One table serves both directions of money movement: a sender pays for
deliveries from it, and a rider withdraws earnings to it (riders and senders
share the ``users`` table). Named ``SavedPaymentMethod`` because
``PaymentMethod`` is already the pay-by enum in :mod:`app.modules.enums`.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped
from app.modules.enums import MomoProvider


class SavedPaymentMethod(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "payment_methods"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    provider: Mapped[MomoProvider] = mapped_column(
        str_enum(MomoProvider, "momo_provider"), nullable=False
    )
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    account_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Paystack transfer-recipient code, created lazily on the first payout to
    # this method. Safe to cache because methods are immutable (no edit route —
    # changing details means delete + re-add, which drops the cache with it).
    paystack_recipient_code: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
