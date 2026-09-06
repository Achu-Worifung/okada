"""Payment ORM model — one record per payment attempt against a delivery."""
from __future__ import annotations

import uuid

from sqlalchemy import Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped
from app.modules.enums import PaymentMethod, PaymentStatus


class Payment(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "payments"

    # A payment is always against a delivery now that the marketplace order flow
    # is gone. It stays nullable rather than becoming NOT NULL because rows
    # written before the pivot may point at an order that no longer exists, and
    # rewriting historical payment records to satisfy a constraint is worse than
    # carrying a nullable column.
    delivery_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("deliveries.id", ondelete="CASCADE"), index=True, nullable=True
    )
    method: Mapped[PaymentMethod] = mapped_column(
        str_enum(PaymentMethod, "payment_method"), nullable=False
    )
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(
        str_enum(PaymentStatus, "payment_status"),
        default=PaymentStatus.PENDING,
        nullable=False,
    )
    # Reference returned by the payment provider (e.g. Paystack transaction ref).
    provider_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
