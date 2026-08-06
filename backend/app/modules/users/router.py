"""HTTP routes for the users module."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.security import CurrentUserId, DbSession
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import (
    OnboardingRead,
    TermsAcceptance,
    UserRead,
    UserUpdate,
)
from app.modules.users.service import UserService

router = APIRouter(prefix="/users", tags=["users"])


def get_user_service(session: DbSession) -> UserService:
    return UserService(UserRepository(session))


UserServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.get("/me", response_model=UserRead)
async def read_me(user_id: CurrentUserId, service: UserServiceDep) -> UserRead:
    user = await service.get(user_id)
    return UserRead.model_validate(user)


@router.patch("/me", response_model=UserRead)
async def update_me(
    payload: UserUpdate, user_id: CurrentUserId, service: UserServiceDep
) -> UserRead:
    user = await service.update(user_id, payload)
    return UserRead.model_validate(user)


@router.get("/me/onboarding", response_model=OnboardingRead)
async def read_onboarding(
    user_id: CurrentUserId, service: UserServiceDep
) -> OnboardingRead:
    """The walkthrough state the app uses to show each coach mark once."""
    user = await service.get(user_id)
    return OnboardingRead.model_validate(user)


@router.post("/me/onboarding/{walkthrough}", response_model=OnboardingRead)
async def complete_walkthrough(
    walkthrough: str, user_id: CurrentUserId, service: UserServiceDep
) -> OnboardingRead:
    """Mark a walkthrough dismissed. ``walkthrough`` is ``sender_send`` (how to
    send a package) or ``rider_cashout`` (how to cash out)."""
    user = await service.mark_walkthrough_seen(user_id, walkthrough)
    return OnboardingRead.model_validate(user)


@router.post("/me/terms", response_model=UserRead)
async def accept_terms(
    payload: TermsAcceptance, user_id: CurrentUserId, service: UserServiceDep
) -> UserRead:
    """Record the user's acceptance of a specific Terms of Service version.

    This is the audit trail behind the sign-up consent gate: the app posts the
    version it just made the user read and accept, and we stamp it with the
    time on their profile."""
    user = await service.accept_terms(user_id, payload.version)
    return UserRead.model_validate(user)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def delete_me(user_id: CurrentUserId, service: UserServiceDep) -> None:
    await service.delete(user_id)
