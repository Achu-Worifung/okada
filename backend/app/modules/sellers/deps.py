"""Seller-dashboard authentication: resolve a session JWT to its account.

Separate from :func:`app.core.security.get_current_user_id` and the developer
portal by the token's ``scope`` claim — a seller session can manage a store and
its orders, but cannot book deliveries as a person or manage API keys.
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.exceptions import UnauthorizedError
from app.core.ratelimit import rate_limit
from app.core.security import SCOPE_SELLER, DbSession, decode_token
from app.core.storage import build_file_storage
from app.modules.sellers.models import SellerAccount
from app.modules.sellers.repository import SellerAccountRepository
from app.modules.sellers.service import SellerService
from app.modules.stores.repository import StoreItemRepository, StoreRepository
from app.modules.stores.service import StoreService
from app.modules.users.repository import UserRepository

# A distinct scheme so the OpenAPI docs list the seller session separately.
_bearer = HTTPBearer(auto_error=False, scheme_name="SellerSession")


def get_store_service(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> StoreService:
    return StoreService(
        stores=StoreRepository(session),
        items=StoreItemRepository(session),
        storage=build_file_storage(settings),
        max_upload_bytes=settings.max_upload_bytes,
    )


StoreServiceDep = Annotated[StoreService, Depends(get_store_service)]


def get_seller_service(
    session: DbSession,
    stores: StoreServiceDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> SellerService:
    return SellerService(
        accounts=SellerAccountRepository(session),
        users=UserRepository(session),
        stores=stores,
        settings=settings,
    )


SellerServiceDep = Annotated[SellerService, Depends(get_seller_service)]


async def get_current_seller(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> SellerAccount:
    if credentials is None:
        raise UnauthorizedError("Sign in to manage your store.")
    subject = decode_token(credentials.credentials, settings, scope=SCOPE_SELLER)
    try:
        account_id = uuid.UUID(subject)
    except ValueError as exc:
        raise UnauthorizedError("Malformed token subject.") from exc

    account = await SellerAccountRepository(session).get(account_id)
    if account is None:
        # The account was deleted while a session was still live.
        raise UnauthorizedError("This account no longer exists.")
    if account.is_suspended:
        raise UnauthorizedError("This account has been suspended.")
    return account


CurrentSeller = Annotated[SellerAccount, Depends(get_current_seller)]

# Brute-force protection on the credential endpoints, per client IP. Fail-open
# without Redis, like every other limiter here.
seller_auth_rate_limit = rate_limit(
    "seller_auth", "seller_auth_limit", "seller_auth_window_s"
)
