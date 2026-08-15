"""HTTP routes for the pre-launch waitlist.

Public and unauthenticated: it is the form on the marketing site, and the whole
point is that the people filling it in do not have accounts yet. That makes it
the one write endpoint a stranger can reach, so it is rate limited per IP.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.ratelimit import rate_limit
from app.core.security import DbSession
from app.modules.waitlist.repository import WaitlistRepository
from app.modules.waitlist.schemas import WaitlistJoin, WaitlistJoinRead
from app.modules.waitlist.service import WaitlistService


def get_waitlist_service(session: DbSession) -> WaitlistService:
    return WaitlistService(entries=WaitlistRepository(session))


WaitlistServiceDep = Annotated[WaitlistService, Depends(get_waitlist_service)]

waitlist_rate_limit = rate_limit(
    "waitlist_join", "waitlist_join_limit", "waitlist_join_window_s"
)

router = APIRouter(prefix="/waitlist", tags=["waitlist"])


@router.post(
    "",
    response_model=WaitlistJoinRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(waitlist_rate_limit)],
)
async def join_waitlist(
    payload: WaitlistJoin, service: WaitlistServiceDep
) -> WaitlistJoinRead:
    """Reserve a launch spot as a buyer, seller or rider.

    Always 201, including for an address already on the list — the response
    body says which it was. Answering a repeat signup with a 409 would tell an
    anonymous caller whether a given email is on the list, and would make the
    site apologise to someone who did nothing wrong.
    """
    return await service.join(payload)
