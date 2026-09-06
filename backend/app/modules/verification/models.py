"""Rider verification documents — one row per (user, document type)."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped
from app.modules.enums import DocumentStatus, DocumentType


class RiderDocument(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "rider_documents"
    __table_args__ = (
        UniqueConstraint("user_id", "type", name="uq_rider_documents_user_type"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[DocumentType] = mapped_column(
        str_enum(DocumentType, "document_type"), nullable=False
    )
    # Path relative to the storage root — never a URL, so the storage backend
    # can change without touching rows.
    file_path: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[DocumentStatus] = mapped_column(
        str_enum(DocumentStatus, "document_status"),
        default=DocumentStatus.PENDING,
        nullable=False,
    )
    # Reviewer feedback shown to the rider when a document is rejected.
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # When this document stops being valid (a licence/insurance/ID expiry).
    # NULL for documents that don't expire (e.g. the selfie) or where no date
    # has been set yet. A background job reminds the rider as this approaches.
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # When we last sent an expiry reminder for *this* document, so the job
    # doesn't re-notify every day. Cleared on re-upload so a renewed document
    # (with a fresh expiry) can be reminded about again.
    expiry_reminded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
