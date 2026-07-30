"""Admin surface for issuing and revoking partner API keys.

Guarded by the same shared ``X-Admin-Key`` secret as rider-verification admin
(:data:`app.modules.verification.deps.AdminGuard`), so key issuance needs no new
admin UI — it satisfies the "backend only" scope.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.core.deps import PaginationDep
from app.modules.api_keys.deps import ApiKeyServiceDep
from app.modules.api_keys.schemas import (
    ApiKeyIssuedResponse,
    ApiKeyIssueRequest,
    ApiKeyRead,
)
from app.modules.verification.deps import AdminGuard

admin_router = APIRouter(
    prefix="/admin/api-keys",
    tags=["admin"],
    dependencies=[AdminGuard],
)


@admin_router.post(
    "", response_model=ApiKeyIssuedResponse, status_code=status.HTTP_201_CREATED
)
async def issue_key(
    payload: ApiKeyIssueRequest, service: ApiKeyServiceDep
) -> ApiKeyIssuedResponse:
    """Mint a partner key. The raw secret is returned once and never again."""
    return await service.issue(
        label=payload.label,
        webhook_url=(str(payload.webhook_url) if payload.webhook_url else None),
    )


@admin_router.get("", response_model=list[ApiKeyRead])
async def list_keys(
    service: ApiKeyServiceDep, pagination: PaginationDep
) -> list[ApiKeyRead]:
    keys = await service.list(limit=pagination.limit, offset=pagination.offset)
    return [ApiKeyRead.model_validate(k) for k in keys]


@admin_router.delete("/{key_id}", response_model=ApiKeyRead)
async def revoke_key(key_id: uuid.UUID, service: ApiKeyServiceDep) -> ApiKeyRead:
    """Revoke a key immediately (idempotent)."""
    key = await service.revoke(key_id)
    return ApiKeyRead.model_validate(key)
