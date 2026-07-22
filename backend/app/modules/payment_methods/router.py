"""HTTP routes for saved payment methods (Mobile Money accounts)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.core.exceptions import NotFoundError
from app.core.security import CurrentUserId, DbSession
from app.modules.payment_methods.models import SavedPaymentMethod
from app.modules.payment_methods.repository import SavedPaymentMethodRepository
from app.modules.payment_methods.schemas import PaymentMethodCreate, PaymentMethodRead

router = APIRouter(prefix="/payment-methods", tags=["payment-methods"])


@router.get("", response_model=list[PaymentMethodRead])
async def list_methods(
    user_id: CurrentUserId, session: DbSession
) -> list[PaymentMethodRead]:
    methods = await SavedPaymentMethodRepository(session).list_for_user(user_id)
    return [PaymentMethodRead.model_validate(m) for m in methods]


@router.post("", response_model=PaymentMethodRead, status_code=status.HTTP_201_CREATED)
async def create_method(
    payload: PaymentMethodCreate, user_id: CurrentUserId, session: DbSession
) -> PaymentMethodRead:
    repo = SavedPaymentMethodRepository(session)
    existing = await repo.list_for_user(user_id)
    # The first method becomes the default automatically.
    make_default = payload.is_default or not existing
    if make_default:
        await repo.clear_default(user_id)
    method = await repo.add(
        SavedPaymentMethod(
            user_id=user_id,
            provider=payload.provider,
            phone=payload.phone,
            account_name=payload.account_name,
            is_default=make_default,
        )
    )
    return PaymentMethodRead.model_validate(method)


@router.delete("/{method_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_method(
    method_id: uuid.UUID, user_id: CurrentUserId, session: DbSession
) -> None:
    repo = SavedPaymentMethodRepository(session)
    method = await repo.get_for_user(method_id, user_id)
    if method is None:
        raise NotFoundError("Payment method not found.")
    await repo.delete(method)


@router.post("/{method_id}/default", response_model=PaymentMethodRead)
async def set_default(
    method_id: uuid.UUID, user_id: CurrentUserId, session: DbSession
) -> PaymentMethodRead:
    repo = SavedPaymentMethodRepository(session)
    method = await repo.get_for_user(method_id, user_id)
    if method is None:
        raise NotFoundError("Payment method not found.")
    await repo.clear_default(user_id)
    method.is_default = True
    return PaymentMethodRead.model_validate(method)
