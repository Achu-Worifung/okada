"""Dependencies for the disputes module."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.security import DbSession
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.disputes.repository import DisputeRepository
from app.modules.disputes.service import DisputeService
from app.modules.notifications.factory import build_notifier
from app.modules.payments.repository import PaymentRepository
from app.modules.tenant_settings.runtime import RuntimeSettingsDep
from app.providers.payments_paystack.factory import build_paystack_provider


def get_dispute_service(
    session: DbSession, settings: RuntimeSettingsDep
) -> DisputeService:
    # Runtime settings, so an operator changing the filing window in the console
    # takes effect on the next request rather than the next deploy.
    return DisputeService(
        DisputeRepository(session),
        DeliveryRepository(session),
        payments=PaymentRepository(session),
        paystack=build_paystack_provider(settings),
        notifier=build_notifier(session, settings),
        settings=settings,
    )


DisputeServiceDep = Annotated[DisputeService, Depends(get_dispute_service)]
