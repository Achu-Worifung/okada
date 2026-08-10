"""HTTP routes for rider withdrawals — mounted under the /riders surface."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import PaginationDep
from app.core.security import CurrentUserId, DbSession
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.payment_methods.repository import SavedPaymentMethodRepository
from app.modules.payouts.repository import PayoutRepository
from app.modules.payouts.schemas import PayoutCreate, PayoutRead
from app.modules.payouts.service import PayoutService
from app.modules.platform.runtime import RuntimeSettingsDep
from app.modules.riders.repository import RiderRepository, RiderShiftRepository
from app.providers.payments_paystack.factory import build_paystack_transfers_provider

router = APIRouter(prefix="/riders", tags=["payouts"])


def get_payout_service(
    session: DbSession, settings: RuntimeSettingsDep
) -> PayoutService:
    # Runtime rather than environment settings: the clearing period is a knob an
    # operator turns in the admin console, and a payout service reading the
    # env-time default would keep holding money against the old value.
    return PayoutService(
        repository=PayoutRepository(session),
        methods=SavedPaymentMethodRepository(session),
        deliveries=DeliveryRepository(session),
        riders=RiderRepository(session),
        transfers=build_paystack_transfers_provider(settings),
        shifts=RiderShiftRepository(session),
        settings=settings,
    )


PayoutServiceDep = Annotated[PayoutService, Depends(get_payout_service)]


@router.post("/payouts", response_model=PayoutRead, status_code=status.HTTP_201_CREATED)
async def request_payout(
    payload: PayoutCreate, user_id: CurrentUserId, service: PayoutServiceDep
) -> PayoutRead:
    payout = await service.request_payout(user_id, payload)
    return PayoutRead.model_validate(payout)


@router.get("/payouts", response_model=list[PayoutRead])
async def list_payouts(
    user_id: CurrentUserId, service: PayoutServiceDep, pagination: PaginationDep
) -> list[PayoutRead]:
    payouts = await service.list_for_user(
        user_id, limit=pagination.limit, offset=pagination.offset
    )
    return [PayoutRead.model_validate(p) for p in payouts]
