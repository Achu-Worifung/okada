"""HTTP routes for in-trip masked calling.

The call endpoints are delivery-scoped and authenticated as a trip participant;
the provider webhook is unauthenticated (the telephony provider posts to it) and
only ever appends to the call log for a session it already knows.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, status

from app.core.security import CurrentUserId
from app.modules.billing.entitlements import require_feature
from app.modules.calls.deps import CallServiceDep
from app.modules.calls.schemas import (
    CallConnection,
    CallRequest,
    CallSessionRead,
)

router = APIRouter(tags=["calls"])

# Masked calling is the clearest per-use cost in the system: Twilio Proxy
# bills us for every minute two people spend on a call we brokered, so the
# routes that can start or read one are gated on the plan (risk C2).
#
# The webhook below is deliberately **not** gated. Twilio calls it, not a
# fleet, and it is how a finished call gets torn down — refusing it because
# a tenant downgraded mid-call would leave a masked number live, which is
# worse in every direction than the minute we were trying not to spend.


@router.post(
    "/deliveries/{delivery_id}/call",
    response_model=CallConnection,
    dependencies=[require_feature("masked_calls")],
)
async def start_call(
    delivery_id: uuid.UUID,
    payload: CallRequest,
    user_id: CurrentUserId,
    service: CallServiceDep,
) -> CallConnection:
    """Open (or reuse) a masked bridge and return the number the caller dials.

    The counterpart's real number is never returned — only a temporary masked
    number that routes through the provider for the life of the trip.
    """
    return await service.initiate(delivery_id, user_id, payload)


@router.post(
    "/deliveries/{delivery_id}/call/sms",
    dependencies=[require_feature("masked_calls")], status_code=status.HTTP_204_NO_CONTENT
)
async def call_sms_fallback(
    delivery_id: uuid.UUID,
    payload: CallRequest,
    user_id: CurrentUserId,
    service: CallServiceDep,
) -> None:
    """Text the target a nudge when a call goes unanswered (fallback path)."""
    await service.notify_sms(delivery_id, user_id, payload)


@router.get(
    "/deliveries/{delivery_id}/calls",
    response_model=list[CallSessionRead],
    dependencies=[require_feature("masked_calls")],
)
async def list_calls(
    delivery_id: uuid.UUID,
    user_id: CurrentUserId,
    service: CallServiceDep,
) -> list[CallSessionRead]:
    """The delivery's call log (masked identifiers only) for dispute resolution."""
    sessions = await service.list_sessions(delivery_id, user_id)
    return [CallSessionRead.model_validate(s) for s in sessions]


@router.post("/calls/webhook", status_code=status.HTTP_204_NO_CONTENT)
async def call_webhook(request: Request, service: CallServiceDep) -> None:
    """Telephony provider callback — appends call outcomes to the log.

    Accepts either form-encoded (Twilio's default) or JSON bodies. Unauthenticated
    by design; a production deployment should additionally verify the provider's
    request signature before trusting the payload.
    """
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        payload = await request.json()
    else:
        payload = dict(await request.form())
    if isinstance(payload, dict):
        await service.record_provider_event(payload)
