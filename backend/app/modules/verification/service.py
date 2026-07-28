"""Rider verification business logic.

Owns the document lifecycle (upload → review → approved) and the derived,
overall verification state the rest of the app gates on. Storage of the file
bytes goes through the :class:`FileStorage` seam; this service only keeps the
relative path.
"""
from __future__ import annotations

import uuid

from app.core.config import Settings
from app.core.exceptions import NotFoundError, ValidationError
from app.core.storage import FileStorage
from app.modules.enums import DocumentStatus, DocumentType, VerificationStatus
from app.modules.verification.models import RiderDocument
from app.modules.verification.repository import RiderDocumentRepository

# The documents every rider must submit, in the order the app should present
# them. Changing this set changes what "verified" requires.
REQUIRED_DOCUMENTS: tuple[DocumentType, ...] = (
    DocumentType.GHANA_CARD,
    DocumentType.LICENSE,
    DocumentType.INSURANCE,
    DocumentType.SELFIE,
)

# What an uploaded document may be — a photo, or a PDF (insurance is often one).
_CONTENT_TYPE_EXTENSIONS: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}


def derive_status(documents: list[RiderDocument]) -> VerificationStatus:
    """The overall verification state implied by the submitted documents."""
    by_type = {doc.type: doc for doc in documents}
    if any(t not in by_type for t in REQUIRED_DOCUMENTS):
        # A rejected document counts as missing (the rider must re-upload it),
        # but we still surface ACTION_NEEDED so they know why.
        if any(d.status is DocumentStatus.REJECTED for d in documents):
            return VerificationStatus.ACTION_NEEDED
        return VerificationStatus.INCOMPLETE

    statuses = {by_type[t].status for t in REQUIRED_DOCUMENTS}
    if DocumentStatus.REJECTED in statuses:
        return VerificationStatus.ACTION_NEEDED
    if DocumentStatus.PENDING in statuses:
        return VerificationStatus.PENDING
    return VerificationStatus.APPROVED


class VerificationService:
    def __init__(
        self,
        repository: RiderDocumentRepository,
        storage: FileStorage,
        settings: Settings,
    ) -> None:
        self._repo = repository
        self._storage = storage
        self._settings = settings

    async def documents(self, user_id: uuid.UUID) -> list[RiderDocument]:
        return await self._repo.list_for_user(user_id)

    def derive(self, documents: list[RiderDocument]) -> VerificationStatus:
        """Overall state, honouring the ``REQUIRE_RIDER_VERIFICATION`` switch.

        With verification off (dev/testing only) every rider reads as approved
        whether or not they have uploaded anything.
        """
        if not self._settings.verification_enforced:
            return VerificationStatus.APPROVED
        return derive_status(documents)

    async def status(self, user_id: uuid.UUID) -> VerificationStatus:
        return self.derive(await self._repo.list_for_user(user_id))

    async def is_verified(self, user_id: uuid.UUID) -> bool:
        return await self.status(user_id) is VerificationStatus.APPROVED

    def missing(self, documents: list[RiderDocument]) -> list[DocumentType]:
        """Required documents not yet approved/pending — i.e. still to upload
        (a rejected document is missing again)."""
        if not self._settings.verification_enforced:
            return []
        blocking = {
            d.type
            for d in documents
            if d.status is not DocumentStatus.REJECTED
        }
        return [t for t in REQUIRED_DOCUMENTS if t not in blocking]

    async def upload(
        self,
        user_id: uuid.UUID,
        doc_type: DocumentType,
        *,
        data: bytes,
        content_type: str | None,
    ) -> RiderDocument:
        ext = _CONTENT_TYPE_EXTENSIONS.get((content_type or "").split(";")[0].strip())
        if ext is None:
            raise ValidationError(
                "Unsupported file type. Upload a JPG, PNG, WebP or PDF."
            )
        if not data:
            raise ValidationError("The uploaded file is empty.")
        if len(data) > self._settings.max_upload_bytes:
            mb = self._settings.max_upload_bytes // (1024 * 1024)
            raise ValidationError(f"File too large. Keep documents under {mb} MB.")

        key = f"rider_documents/{user_id}/{doc_type.value}{ext}"
        path = await self._storage.save(key=key, data=data)

        # Auto-approve in dev (no reviewers, no Firebase, no keys) so the whole
        # rider flow can be exercised end to end, and likewise whenever the
        # verification gate is switched off. Production reviews for real.
        approved = (
            not self._settings.providers_live
            or not self._settings.verification_enforced
        )
        new_status = DocumentStatus.APPROVED if approved else DocumentStatus.PENDING

        existing = await self._repo.get_for_user(user_id, doc_type)
        if existing is not None:
            existing.file_path = path
            existing.status = new_status
            existing.note = None
            await self._repo.session.flush()
            return existing
        return await self._repo.add(
            RiderDocument(
                user_id=user_id,
                type=doc_type,
                file_path=path,
                status=new_status,
            )
        )

    async def review(
        self, document_id: uuid.UUID, status: DocumentStatus, note: str | None
    ) -> RiderDocument:
        if status not in (DocumentStatus.APPROVED, DocumentStatus.REJECTED):
            raise ValidationError("Review status must be approved or rejected.")
        document = await self._repo.get(document_id)
        if document is None:
            raise NotFoundError("Document not found.")
        document.status = status
        document.note = note
        await self._repo.session.flush()
        return document

    async def load_file(
        self, document_id: uuid.UUID, user_id: uuid.UUID | None
    ) -> bytes:
        """Read a document's bytes. When ``user_id`` is given, only that owner's
        document is returned; ``None`` (admin) may read any."""
        if user_id is not None:
            document = await self._repo.get_owned(document_id, user_id)
        else:
            document = await self._repo.get(document_id)
        if document is None:
            raise NotFoundError("Document not found.")
        return await self._storage.load(document.file_path)
