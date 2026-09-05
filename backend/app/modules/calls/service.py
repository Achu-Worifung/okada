"""Masked-calling orchestration.

Owns the rules for who may call whom during a trip, and turns an authorized
request into a masked number the caller can dial — never exposing either party's
real number. A session is created lazily on the first call between a pair and
reused thereafter; the delivery lifecycle closes it when the trip ends.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ProviderError,
    ValidationError,
)
from app.core.logging import get_logger
from app.modules.calls.models import CallEvent, CallSession
from app.modules.calls.repository import CallSessionRepository
from app.modules.calls.schemas import CallConnection, CallRequest
from app.modules.deliveries.models import Delivery
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.enums import DeliveryStatus
from app.modules.tenants.presentation import fleet_presence
from app.modules.users.repository import UserRepository
from app.providers.sms.base import SmsSender
from app.providers.telephony.base import CallProvider

logger = get_logger(__name__)

# Calling is available for the whole active trip — from a rider being assigned
# right through to hand-over — but not before dispatch or after completion.
_ACTIVE_STATUSES = frozenset(
    {DeliveryStatus.ACCEPTED, DeliveryStatus.PICKED_UP, DeliveryStatus.IN_TRANSIT}
)

# The only pairings the product allows: rider ↔ sender and rider ↔ recipient.
_ALLOWED_TARGETS: dict[str, frozenset[str]] = {
    "rider": frozenset({"sender", "recipient"}),
    "sender": frozenset({"rider"}),
}


@dataclass(frozen=True, slots=True)
class _Party:
    role: str
    phone: str
    label: str


class CallService:
    def __init__(
        self,
        *,
        deliveries: DeliveryRepository,
        users: UserRepository,
        sessions: CallSessionRepository,
        provider: CallProvider,
        sms_sender: SmsSender,
        session_ttl_s: int,
        settings: Settings | None = None,
    ) -> None:
        self._deliveries = deliveries
        self._users = users
        self._sessions = sessions
        self._provider = provider
        self._sms = sms_sender
        self._ttl_s = session_ttl_s
        self._settings = settings or get_settings()

    # ----- public API --------------------------------------------------------

    async def initiate(
        self, delivery_id: uuid.UUID, caller_id: uuid.UUID, request: CallRequest
    ) -> CallConnection:
        """Return the masked number ``caller_id`` should dial to reach ``target``."""
        delivery, caller, target = await self._resolve(delivery_id, caller_id, request)

        session = await self._sessions.get_active_between(
            delivery_id, caller.phone, target.phone
        )
        if session is None:
            session = await self._open_session(delivery, request, caller, target)

        dial_number = session.proxy_for_phone(caller.phone)
        if dial_number is None:  # pragma: no cover - defensive; both legs stored
            raise ProviderError("No masked number is available for this call.")
        return CallConnection(
            session_id=session.id,
            target=request.target,
            target_label=target.label,
            dial_number=dial_number,
        )

    async def notify_sms(
        self, delivery_id: uuid.UUID, caller_id: uuid.UUID, request: CallRequest
    ) -> None:
        """Fallback when a call goes unanswered: text the target a nudge.

        Uses the app's own SMS number (the recipient already gets their handover
        code from it), so it reveals nothing about the caller's real number.
        """
        _, caller, target = await self._resolve(delivery_id, caller_id, request)
        # The fleet's name, not ours: the person being nudged is a recipient,
        # and the rider knocking on their door works for the fleet.
        fleet = await fleet_presence(self._deliveries.session, self._settings)
        who = f"Your {fleet.name} rider" if caller.role == "rider" else f"Your {fleet.name} sender"
        message = (
            f"{who} tried to reach you about your delivery and couldn't get "
            f"through. Please call back or stay reachable — they'll try again."
        )
        try:
            await self._sms.send(target.phone, message)
        except ProviderError:
            # Best-effort — a failed nudge must not surface as a call failure.
            logger.warning("call_sms_fallback_failed", delivery_id=str(delivery_id))

    async def list_sessions(
        self, delivery_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[CallSession]:
        """The delivery's call log, for a participant (dispute resolution)."""
        delivery = await self._deliveries.get(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if user_id not in (delivery.sender_id, delivery.rider_id):
            raise ForbiddenError("You do not have access to this delivery.")
        return await self._sessions.list_for_delivery(delivery_id)

    async def end_delivery_calls(self, delivery_id: uuid.UUID) -> None:
        """Close every active masked session for a delivery (trip completed)."""
        active = await self._sessions.list_active_for_delivery(delivery_id)
        now = datetime.now(UTC)
        for session in active:
            try:
                await self._provider.end_session(session.provider_session_id)
            except ProviderError:
                # Teardown is best-effort; the provider TTL is the backstop.
                logger.warning(
                    "call_session_teardown_failed",
                    session_id=str(session.id),
                )
            session.status = "ended"
            session.ended_at = now
        if active:
            await self._sessions.session.flush()

    async def record_provider_event(self, payload: dict) -> None:
        """Append a provider callback to a session's log (best-effort, lenient)."""
        parsed = _parse_provider_event(payload)
        if parsed is None:
            return
        session = await self._sessions.get_by_provider_id(parsed.session_id)
        if session is None:
            return
        await self._sessions.add_event(
            CallEvent(
                call_session_id=session.id,
                provider_call_id=parsed.call_id,
                from_role=_role_for_phone(session, parsed.from_phone),
                to_role=_role_for_phone(session, parsed.to_phone),
                status=parsed.status,
                duration_s=parsed.duration_s,
            )
        )

    # ----- internal ----------------------------------------------------------

    async def _resolve(
        self, delivery_id: uuid.UUID, caller_id: uuid.UUID, request: CallRequest
    ) -> tuple[Delivery, _Party, _Party]:
        """Authorize the caller and resolve both parties' roles/phones/labels."""
        delivery = await self._deliveries.get_with_events(delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")

        caller_role = self._caller_role(delivery, caller_id)
        if delivery.status not in _ACTIVE_STATUSES:
            raise ConflictError("Calling is only available during an active trip.")

        if request.target not in _ALLOWED_TARGETS.get(caller_role, frozenset()):
            raise ForbiddenError(
                f"A {caller_role} cannot call the {request.target}."
            )

        caller = await self._party(delivery, caller_role, caller_id=caller_id)
        target = await self._party(delivery, request.target, stop_id=request.stop_id)
        if caller.phone == target.phone:
            raise ValidationError("You cannot call your own number.")
        return delivery, caller, target

    def _caller_role(self, delivery: Delivery, caller_id: uuid.UUID) -> str:
        if delivery.rider_id is not None and caller_id == delivery.rider_id:
            return "rider"
        if caller_id == delivery.sender_id:
            return "sender"
        raise ForbiddenError("You are not a participant in this delivery.")

    async def _party(
        self,
        delivery: Delivery,
        role: str,
        *,
        caller_id: uuid.UUID | None = None,
        stop_id: uuid.UUID | None = None,
    ) -> _Party:
        if role == "recipient":
            return self._recipient_party(delivery, stop_id)
        # rider / sender are app users — look up their real number.
        user_id = delivery.rider_id if role == "rider" else delivery.sender_id
        if user_id is None:
            raise ConflictError("No rider is assigned to this delivery yet.")
        user = await self._users.get(user_id)
        if user is None or not user.phone:
            raise NotFoundError(f"No number on file for the {role}.")
        default_label = "Your rider" if role == "rider" else "Sender"
        return _Party(role=role, phone=user.phone, label=user.name or default_label)

    def _recipient_party(
        self, delivery: Delivery, stop_id: uuid.UUID | None
    ) -> _Party:
        if stop_id is not None:
            stop = next((s for s in delivery.stops if s.id == stop_id), None)
            if stop is None:
                raise NotFoundError("Stop not found on this delivery.")
            phone, name = stop.recipient_phone, stop.recipient_name
        else:
            phone, name = delivery.recipient_phone, delivery.recipient_name
        if not phone:
            raise ValidationError("No number on file for this recipient.")
        return _Party(role="recipient", phone=phone, label=name or "Recipient")

    async def _open_session(
        self,
        delivery: Delivery,
        request: CallRequest,
        caller: _Party,
        target: _Party,
    ) -> CallSession:
        proxy = await self._provider.create_session(
            reference=str(delivery.id),
            party_a=caller.phone,
            party_b=target.phone,
            ttl_s=self._ttl_s,
        )
        caller_proxy = proxy.proxy_for(caller.phone)
        target_proxy = proxy.proxy_for(target.phone)
        if caller_proxy is None or target_proxy is None:
            raise ProviderError("Telephony provider did not mask both numbers.")
        return await self._sessions.add(
            CallSession(
                delivery_id=delivery.id,
                stop_id=request.stop_id if target.role == "recipient" else None,
                provider_session_id=proxy.session_id,
                party_a_role=caller.role,
                party_a_phone=caller.phone,
                party_a_proxy=caller_proxy,
                party_b_role=target.role,
                party_b_phone=target.phone,
                party_b_proxy=target_proxy,
            )
        )


def _role_for_phone(session: CallSession, phone: str | None) -> str | None:
    if phone is None:
        return None
    if phone == session.party_a_phone:
        return session.party_a_role
    if phone == session.party_b_phone:
        return session.party_b_role
    return None


@dataclass(frozen=True, slots=True)
class _ProviderEvent:
    session_id: str
    status: str
    duration_s: int | None
    call_id: str | None
    from_phone: str | None
    to_phone: str | None


def _parse_provider_event(payload: dict) -> _ProviderEvent | None:
    """Normalize a telephony callback into a log entry.

    Twilio Proxy's out-of-session and interaction callbacks vary in shape (and
    nest some fields as a JSON string in ``interactionData``), so this reads a
    tolerant set of key spellings rather than assuming one exact schema. Returns
    None when there's no session id or status to record.
    """
    data = dict(payload)
    nested = data.get("interactionData")
    if isinstance(nested, str):
        try:
            data.update(json.loads(nested))
        except (ValueError, TypeError):
            pass
    elif isinstance(nested, dict):
        data.update(nested)

    session_id = _first(
        data, "interactionSessionSid", "sessionSid", "SessionSid", "session_sid"
    )
    status = _first(
        data,
        "outbound_resource_status",
        "CallStatus",
        "status",
        "Status",
        "type",
    )
    if not session_id or not status:
        return None

    duration_raw = _first(data, "duration", "CallDuration", "outbound_resource_duration")
    try:
        duration_s = int(duration_raw) if duration_raw is not None else None
    except (ValueError, TypeError):
        duration_s = None

    return _ProviderEvent(
        session_id=session_id,
        status=str(status),
        duration_s=duration_s,
        call_id=_first(data, "callSid", "CallSid", "outbound_resource_sid"),
        from_phone=_first(data, "From", "from", "inbound_participant"),
        to_phone=_first(data, "To", "to", "outbound_participant"),
    )


def _first(data: dict, *keys: str) -> str | None:
    for key in keys:
        value = data.get(key)
        if value not in (None, ""):
            return str(value)
    return None
