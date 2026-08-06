"""Schemas for rider verification."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.enums import DocumentStatus, DocumentType, VerificationStatus


class RiderDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: DocumentType
    status: DocumentStatus
    note: str | None
    expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class VerificationRead(BaseModel):
    """The rider's verification dashboard: overall state, the documents still
    required, and every document already submitted."""

    status: VerificationStatus
    required: list[DocumentType]
    missing: list[DocumentType]
    documents: list[RiderDocumentRead]


class DocumentReview(BaseModel):
    """Admin decision on one submitted document."""

    status: DocumentStatus = Field(
        description="approved or rejected (pending is a no-op)."
    )
    note: str | None = Field(default=None, max_length=255)
    # The document's expiry, as read off the document itself. Optional — omit
    # for documents that don't expire (e.g. the selfie). Setting it arms the
    # renewal reminder job.
    expires_at: datetime | None = None
