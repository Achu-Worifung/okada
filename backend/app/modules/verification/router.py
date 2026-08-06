"""HTTP routes for rider verification — rider uploads + admin review."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import Response

from app.core.security import CurrentUserId
from app.modules.enums import DocumentType
from app.modules.verification.deps import AdminGuard, VerificationServiceDep
from app.modules.verification.schemas import (
    DocumentReview,
    RiderDocumentRead,
    VerificationRead,
)
from app.modules.verification.service import REQUIRED_DOCUMENTS

router = APIRouter(prefix="/riders/verification", tags=["verification"])


@router.get("", response_model=VerificationRead)
async def get_verification(
    user_id: CurrentUserId, service: VerificationServiceDep
) -> VerificationRead:
    """The rider's verification dashboard: overall status + document states."""
    documents = await service.documents(user_id)
    return VerificationRead(
        status=service.derive(documents),
        required=list(REQUIRED_DOCUMENTS),
        missing=service.missing(documents),
        documents=[RiderDocumentRead.model_validate(d) for d in documents],
    )


@router.put("/documents/{doc_type}", response_model=RiderDocumentRead)
async def upload_document(
    doc_type: DocumentType,
    user_id: CurrentUserId,
    service: VerificationServiceDep,
    file: Annotated[UploadFile, File()],
    expires_at: Annotated[datetime | None, Form()] = None,
) -> RiderDocumentRead:
    """Upload (or replace) one verification document. Re-uploading resets it to
    pending review. ``expires_at`` is optional — the rider can supply the
    document's own expiry (licence, insurance, ID) to arm renewal reminders."""
    data = await file.read()
    document = await service.upload(
        user_id,
        doc_type,
        data=data,
        content_type=file.content_type,
        expires_at=expires_at,
    )
    return RiderDocumentRead.model_validate(document)


@router.get("/documents/{document_id}/file")
async def download_own_document(
    document_id: uuid.UUID,
    user_id: CurrentUserId,
    service: VerificationServiceDep,
) -> Response:
    """Serve the rider's own document image back (for review-before-submit)."""
    data = await service.load_file(document_id, user_id)
    return Response(content=data, media_type=_sniff_media_type(data))


# --- Admin review (guarded by X-Admin-Key) --------------------------------

admin_router = APIRouter(
    prefix="/admin/verification",
    tags=["verification-admin"],
    dependencies=[AdminGuard],
)


@admin_router.post("/documents/{document_id}/review", response_model=RiderDocumentRead)
async def review_document(
    document_id: uuid.UUID,
    payload: DocumentReview,
    service: VerificationServiceDep,
) -> RiderDocumentRead:
    """Approve or reject a submitted document."""
    document = await service.review(
        document_id, payload.status, payload.note, payload.expires_at
    )
    return RiderDocumentRead.model_validate(document)


@admin_router.get("/documents/{document_id}/file")
async def admin_download_document(
    document_id: uuid.UUID, service: VerificationServiceDep
) -> Response:
    """Serve any rider's document for review."""
    data = await service.load_file(document_id, user_id=None)
    return Response(content=data, media_type=_sniff_media_type(data))


def _sniff_media_type(data: bytes) -> str:
    """Best-effort content sniff from magic bytes so browsers render inline."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF"):
        return "application/pdf"
    return "application/octet-stream"
