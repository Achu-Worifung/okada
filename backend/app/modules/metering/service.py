"""Recording what we spent, and refusing to spend past a cap.

Two jobs that belong together because the second is impossible without the
first. The cap is the reason this is not merely bookkeeping: one fleet importing
five thousand jobs overnight must not be able to spend four figures of our
money, and the only way to stop that is to be counting as it happens.

**The cap degrades comms policy; it never strands a package.** That distinction
is the whole design and it is not a nicety. A recipient waiting for a parcel,
holding a tracking link and a handover PIN, is a real person who did not choose
their courier's billing plan. So an essential send — that link, that PIN, on a
live delivery — goes out whatever the budget says. A bulk announcement does not.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.tenancy import active_tenant_id
from app.modules.enums import UsageKind
from app.modules.metering.models import UsageEvent
from app.modules.tenants.models import Tenant

logger = get_logger(__name__)

#: Where we start warning. Not enforced here — the console reads it — but kept
#: beside the hard stop so the two cannot drift.
WARN_AT = 0.8


@dataclass(frozen=True, slots=True)
class Spend:
    """This month's provider spend against this fleet's budget."""

    spent_minor: int
    budget_minor: int | None

    @property
    def uncapped(self) -> bool:
        return self.budget_minor is None or self.budget_minor <= 0

    @property
    def fraction(self) -> float:
        if self.uncapped:
            return 0.0
        return self.spent_minor / self.budget_minor

    @property
    def exhausted(self) -> bool:
        return not self.uncapped and self.spent_minor >= self.budget_minor

    @property
    def warning(self) -> bool:
        return not self.uncapped and self.fraction >= WARN_AT


def _month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


class MeteringService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(
        self,
        kind: UsageKind,
        *,
        external_event_id: str,
        provider_cost_minor: int = 0,
        delivery_id: uuid.UUID | None = None,
        provider: str = "",
    ) -> bool:
        """Note one metered call. False if it was already recorded.

        Idempotent on ``(tenant, external_event_id)``, because everything
        upstream of here retries: a redelivered Celery task or a replayed
        webhook must not bill a fleet twice for one text.
        """
        event = UsageEvent(
            kind=kind,
            delivery_id=delivery_id,
            provider_cost_minor=provider_cost_minor,
            external_event_id=external_event_id,
            provider=provider,
        )
        try:
            # A SAVEPOINT, not the outer transaction. A plain rollback here
            # would undo the delivery this meter is attached to — failing a real
            # job because we tried to bill for it twice, which is the worst
            # possible way for an accounting detail to behave.
            async with self._session.begin_nested():
                self._session.add(event)
                await self._session.flush()
        except IntegrityError:
            logger.info("usage_event_duplicate", external_event_id=external_event_id)
            return False
        return True

    async def spend_this_month(self) -> Spend:
        """What this fleet has cost us since the 1st, against its budget."""
        total = await self._session.execute(
            select(func.coalesce(func.sum(UsageEvent.provider_cost_minor), 0)).where(
                UsageEvent.occurred_at >= _month_start()
            )
        )
        tenant = await self._session.get(Tenant, active_tenant_id())
        budget = tenant.monthly_provider_budget_minor if tenant else None
        return Spend(spent_minor=int(total.scalar_one()), budget_minor=budget)

    async def may_send(self, *, essential: bool) -> bool:
        """Whether a send is allowed right now.

        ``essential=True`` is always yes, and that is deliberate rather than a
        loophole. The cap exists to stop *us* being surprised by a bill; a
        recipient with a parcel in the air did not choose their courier's
        billing plan, and cutting their handover PIN to save two-tenths of a
        pesewa would be the wrong trade in every direction — support, safety and
        the fleet's own customers.
        """
        if essential:
            return True
        spend = await self.spend_this_month()
        if spend.exhausted:
            logger.warning(
                "provider_budget_exhausted",
                spent_minor=spend.spent_minor,
                budget_minor=spend.budget_minor,
            )
            return False
        return True
