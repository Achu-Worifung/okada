"""HTTP routes for the seller dashboard portal (self-serve store onboarding).

Authenticated by a portal session JWT (``scope=seller``). These are the endpoints
a seller's browser calls to sign in; store, catalog and order management live on
the same ``/seller`` prefix in :mod:`app.modules.stores.router` and
:mod:`app.modules.orders.router`.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.modules.email.deps import email_verify_send_rate_limit
from app.modules.email.schemas import VerificationSentResponse, VerifyEmailRequest
from app.core.security import DbSession
from app.modules.sellers.deps import (
    CurrentSeller,
    SellerServiceDep,
    StoreServiceDep,
    seller_auth_rate_limit,
)
from app.modules.sellers.schemas import (
    PasswordChange,
    SellerAuthResponse,
    SellerLoginRequest,
    SellerProfileUpdate,
    SellerRead,
    SellerRegisterRequest,
)
from app.modules.sellers.stats import SellerStats, SellerStatsService

router = APIRouter(prefix="/seller", tags=["seller"])


@router.post(
    "/register",
    response_model=SellerAuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(seller_auth_rate_limit)],
)
async def register(
    payload: SellerRegisterRequest, service: SellerServiceDep
) -> SellerAuthResponse:
    """Create a seller account (and its store) and sign it straight in."""
    return await service.register(
        email=payload.email,
        password=payload.password,
        store_name=payload.store_name,
    )


@router.post(
    "/login",
    response_model=SellerAuthResponse,
    dependencies=[Depends(seller_auth_rate_limit)],
)
async def login(
    payload: SellerLoginRequest, service: SellerServiceDep
) -> SellerAuthResponse:
    return await service.login(email=payload.email, password=payload.password)


@router.get("/me", response_model=SellerRead)
async def me(account: CurrentSeller) -> SellerRead:
    return SellerRead.model_validate(account)


@router.post("/verify-email", response_model=SellerRead)
async def confirm_email(
    payload: VerifyEmailRequest, service: SellerServiceDep
) -> SellerRead:
    """Spend a confirmation link. Session-free — a seller routinely signs up on
    a laptop and reads the mail on their phone."""
    account = await service.confirm_email(payload.token)
    return SellerRead.model_validate(account)


@router.post(
    "/verify-email/send",
    response_model=VerificationSentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(email_verify_send_rate_limit)],
)
async def resend_verification(
    account: CurrentSeller, service: SellerServiceDep
) -> VerificationSentResponse:
    """Send the confirmation link again, retiring any still outstanding."""
    return await service.resend_verification(account)


@router.put("/me", response_model=SellerRead)
async def update_me(
    payload: SellerProfileUpdate,
    account: CurrentSeller,
    service: SellerServiceDep,
) -> SellerRead:
    """Change your own email and/or SMS number."""
    updated = await service.update_profile(account, payload)
    return SellerRead.model_validate(updated)


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_my_password(
    payload: PasswordChange,
    account: CurrentSeller,
    service: SellerServiceDep,
) -> None:
    """Change your own password (requires the current one)."""
    await service.change_password(account, payload)


@router.get("/stats", response_model=SellerStats)
async def store_stats(
    account: CurrentSeller, stores: StoreServiceDep, session: DbSession
) -> SellerStats:
    """Everything the dashboard's overview screen draws, in one request.

    One round trip rather than six: this is the first thing a seller sees after
    signing in, often on a phone on mobile data.
    """
    store = await stores.get_for_seller(account.id)
    return await SellerStatsService(session).for_store(store.id)
