"""Rules for saved payment methods, shared by the app and the Partner API.

Both surfaces save Mobile Money accounts and both need the same two answers:
which method a new one displaces, and which one to debit when a booking names
none. Keeping that here means the partner router can't drift from the app.
"""
from __future__ import annotations

import uuid

from app.modules.payment_methods.models import SavedPaymentMethod
from app.modules.payment_methods.repository import SavedPaymentMethodRepository
from app.modules.payment_methods.schemas import PaymentMethodCreate


async def add_for_user(
    repository: SavedPaymentMethodRepository,
    user_id: uuid.UUID,
    payload: PaymentMethodCreate,
) -> SavedPaymentMethod:
    """Save a MoMo account for ``user_id``.

    The first method saved becomes the default whether or not it was asked for:
    an account holding methods but no default has nothing to fall back on, which
    is precisely the state a partner booking must never find itself in.
    """
    existing = await repository.list_for_user(user_id)
    make_default = payload.is_default or not existing
    if make_default:
        await repository.clear_default(user_id)
    return await repository.add(
        SavedPaymentMethod(
            user_id=user_id,
            provider=payload.provider,
            phone=payload.phone,
            account_name=payload.account_name,
            is_default=make_default,
        )
    )


async def default_for_user(
    repository: SavedPaymentMethodRepository, user_id: uuid.UUID
) -> SavedPaymentMethod | None:
    """The account to debit when a booking doesn't name one."""
    methods = await repository.list_for_user(user_id)
    return next((method for method in methods if method.is_default), None)
