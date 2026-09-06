"""Proof of delivery: the photo files and the handover codes.

Split out of :class:`~app.modules.deliveries.service.DeliveryService`, which
had grown to eleven collaborators. This is the cleanest seam in it: file
storage and the SMS sender are used by nothing else in the delivery aggregate,
so moving these methods takes two dependencies with them rather than leaving
them threaded through a class that mostly doesn't care.

Ownership and lifecycle checks stay here too — "is this the assigned rider",
"is the delivery actually out for delivery" — because they guard the upload
itself, not the transition around it.
"""
from __future__ import annotations

import uuid

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from app.core.logging import get_logger
from app.core.storage import FileStorage
from app.modules.deliveries.models import Delivery, DeliveryStop
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.schemas import DeliveryStatusUpdate
from app.modules.enums import DeliveryStatus, VerificationMethod
from app.modules.tenants.presentation import fleet_presence
from app.providers.sms.base import SmsSender

logger = get_logger(__name__)

# Content types a proof photo may arrive as, mapped to the stored extension.
PROOF_EXTENSIONS: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


class DeliveryProofService:
    def __init__(
        self,
        *,
        repository: DeliveryRepository,
        storage: FileStorage | None = None,
        sms_sender: SmsSender | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._repository = repository
        self._storage = storage
        self._sms = sms_sender
        self._settings = settings or get_settings()

    # ----- photo upload -----------------------------------------------------

    async def set_delivery_photo(
        self,
        delivery_id: uuid.UUID,
        rider_id: uuid.UUID,
        *,
        data: bytes,
        content_type: str | None,
    ) -> None:
        """The assigned rider uploads the proof photo for the final drop."""
        delivery = await self._writable_delivery(delivery_id, rider_id)
        ext = self._extension(content_type, data)
        key = f"delivery_proofs/{delivery_id}{ext}"
        delivery.proof_photo_path = await self._storage.save(key=key, data=data)
        await self._repository.session.flush()

    async def set_stop_photo(
        self,
        delivery_id: uuid.UUID,
        rider_id: uuid.UUID,
        stop_id: uuid.UUID,
        *,
        data: bytes,
        content_type: str | None,
    ) -> None:
        """The assigned rider uploads a waypoint's proof photo."""
        delivery = await self._writable_delivery(delivery_id, rider_id)
        ext = self._extension(content_type, data)
        stop = next((s for s in delivery.stops if s.id == stop_id), None)
        if stop is None:
            raise NotFoundError("Stop not found.")

        key = f"delivery_proofs/{delivery_id}/stops/{stop_id}{ext}"
        stop.proof_photo_path = await self._storage.save(key=key, data=data)
        await self._repository.session.flush()

    # ----- photo retrieval --------------------------------------------------
    #
    # The caller does the sender-ownership check and hands the delivery in,
    # because it already loaded it for that purpose.

    async def load_delivery_photo(self, delivery: Delivery) -> bytes:
        if self._storage is None or delivery.proof_photo_path is None:
            raise NotFoundError("No proof photo for this delivery.")
        return await self._storage.load(delivery.proof_photo_path)

    async def load_stop_photo(self, delivery: Delivery, stop_id: uuid.UUID) -> bytes:
        stop = next((s for s in delivery.stops if s.id == stop_id), None)
        if self._storage is None or stop is None or stop.proof_photo_path is None:
            raise NotFoundError("No proof photo for this stop.")
        return await self._storage.load(stop.proof_photo_path)

    # ----- proof checks -----------------------------------------------------

    def check_delivery_proof(
        self, delivery: Delivery, payload: DeliveryStatusUpdate
    ) -> None:
        """Block completion unless the sender's chosen proof is satisfied."""
        method = delivery.verification_method
        if method is VerificationMethod.OTP:
            if not payload.code or payload.code != delivery.verification_code:
                raise ValidationError(
                    "Incorrect PIN. Ask the recipient for the PIN we texted "
                    "them.",
                    details={"reason": "otp_mismatch"},
                )
        elif method is VerificationMethod.PHOTO:
            if delivery.proof_photo_path is None:
                raise ConflictError(
                    "Add a proof-of-delivery photo before completing.",
                    details={"reason": "proof_required"},
                )

    def check_stop_proof(
        self, method: VerificationMethod, stop: DeliveryStop, code: str | None
    ) -> None:
        """Block a waypoint completion unless its proof is satisfied."""
        if method is VerificationMethod.OTP:
            if not code or code != stop.verification_code:
                raise ValidationError(
                    "Incorrect PIN for this stop. Ask the recipient for the "
                    "PIN we texted them.",
                    details={"reason": "otp_mismatch"},
                )
        elif method is VerificationMethod.PHOTO:
            if stop.proof_photo_path is None:
                raise ConflictError(
                    "Add a proof-of-delivery photo for this stop first.",
                    details={"reason": "proof_required"},
                )

    # ----- handover codes ---------------------------------------------------

    async def notify_recipients(self, delivery: Delivery) -> None:
        """Best-effort SMS to every recipient — the final drop and each waypoint
        — the moment a rider is assigned: a link to follow the delivery live on
        the web, plus the handover PIN when the sender chose OTP verification.

        The recipient isn't assumed to have the app, so the tracking link is how
        they see the rider and progress; the PIN rides along in the same message
        when there is one. A failure here must never block the rider being
        assigned the job."""
        if self._sms is None:
            return
        # The fleet's name and the fleet's link — never ours. This message goes
        # to the fleet's customer's customer, who has no idea we exist and no
        # reason to; see modules/tenants/presentation.py.
        fleet = await fleet_presence(self._repository.session, self._settings)
        link = fleet.tracking_link(delivery.id)
        is_otp = delivery.verification_method is VerificationMethod.OTP
        targets = [(delivery.recipient_phone, delivery.verification_code)]
        targets += [(s.recipient_phone, s.verification_code) for s in delivery.stops]
        for phone, code in targets:
            if not phone:
                continue
            message = (
                f"Your {fleet.name} delivery is on the way. Track it live: {link}"
            )
            if is_otp and code:
                message += (
                    f" Your handover PIN is {code} — give it to the rider "
                    f"on drop-off."
                )
            try:
                await self._sms.send(phone, message)
            except Exception as exc:  # noqa: BLE001 - best-effort, never fatal
                logger.warning("recipient_sms_failed", error=str(exc))

    # ----- internals --------------------------------------------------------

    async def _writable_delivery(
        self, delivery_id: uuid.UUID, rider_id: uuid.UUID
    ) -> Delivery:
        """The delivery, if this rider is allowed to attach proof to it now."""
        if self._storage is None:
            raise ConflictError("File storage is not configured.")
        delivery = await self._repository.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.rider_id != rider_id:
            raise ForbiddenError("You are not the rider for this delivery.")
        if delivery.status not in (DeliveryStatus.PICKED_UP, DeliveryStatus.IN_TRANSIT):
            raise ConflictError("The delivery isn't out for delivery yet.")
        return delivery

    @staticmethod
    def _extension(content_type: str | None, data: bytes) -> str:
        ext = PROOF_EXTENSIONS.get((content_type or "").split(";")[0].strip())
        if ext is None:
            raise ValidationError("Proof must be a JPG, PNG or WebP photo.")
        if not data:
            raise ValidationError("The uploaded photo is empty.")
        return ext
