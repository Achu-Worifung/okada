"""Rules for saved payment methods, shared by the app and the Partner API.

Both surfaces save Mobile Money accounts and both need the same two answers:
which method a new one displaces, and which one to debit when a booking names
none. Keeping that here means the partner router can't drift from the app.
"""
from __future__ import annotations

import uuid

from app.core.exceptions import AppError, ProviderError
from app.core.logging import get_logger
from app.modules.payment_methods.models import SavedPaymentMethod
from app.modules.payment_methods.repository import SavedPaymentMethodRepository
from app.modules.payment_methods.schemas import PaymentMethodCreate
from app.providers.payments_paystack.base import PaystackProvider

logger = get_logger(__name__)


async def add_for_user(
    repository: SavedPaymentMethodRepository,
    user_id: uuid.UUID,
    payload: PaymentMethodCreate,
    *,
    paystack: PaystackProvider,
) -> SavedPaymentMethod:
    """Verify a MoMo account exists, then save it for ``user_id``.

    The first method saved becomes the default whether or not it was asked for:
    an account holding methods but no default has nothing to fall back on, which
    is precisely the state a partner booking must never find itself in.
    """
    account_name = await _verify(payload, paystack=paystack)
    existing = await repository.list_for_user(user_id)
    make_default = payload.is_default or not existing
    if make_default:
        await repository.clear_default(user_id)
    return await repository.add(
        SavedPaymentMethod(
            user_id=user_id,
            provider=payload.provider,
            phone=payload.phone,
            account_name=account_name,
            is_default=make_default,
        )
    )


async def _verify(
    payload: PaymentMethodCreate, *, paystack: PaystackProvider
) -> str:
    """The name to store, having checked the network knows this number.

    Catching a wrong number here rather than at the first booking is the whole
    point: by then a rider is already riding to a pickup, and the debit failing
    is a delivery in flight with no money behind it.

    Two failures, deliberately treated differently. A network that says the
    number does not exist is a definite answer and the account is refused. Being
    unable to *reach* Paystack is not an answer, and refusing on it would mean a
    provider outage locks every partner out of setting up billing — so that case
    saves the account unverified and says so in the log.
    """
    try:
        resolved = await paystack.resolve_momo_account(
            phone=payload.phone, provider=payload.provider.value
        )
    except ProviderError:
        logger.warning(
            "momo_verification_unavailable",
            provider=payload.provider.value,
            # The number itself stays out of the logs.
            phone_suffix=payload.phone[-4:],
        )
        return payload.account_name

    if resolved is None:
        raise AppError(
            f"That number is not a {payload.provider.value.upper()} Mobile Money "
            "account. Check the number and the network it belongs to."
        )
    # Paystack's copy of the holder wins when it has one: a name that does not
    # match the account is the usual reason a debit is declined.
    return resolved.account_name or payload.account_name


async def default_for_user(
    repository: SavedPaymentMethodRepository, user_id: uuid.UUID
) -> SavedPaymentMethod | None:
    """The account to debit when a booking doesn't name one."""
    methods = await repository.list_for_user(user_id)
    return next((method for method in methods if method.is_default), None)
