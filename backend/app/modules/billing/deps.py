"""Dependencies for the billing module."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.security import DbSession
from app.modules.billing.service import BillingService


def get_billing_service(session: DbSession) -> BillingService:
    return BillingService(session)


BillingServiceDep = Annotated[BillingService, Depends(get_billing_service)]
