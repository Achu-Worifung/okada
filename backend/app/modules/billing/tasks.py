"""Celery task: keep each fleet's open invoice current.

Runs nightly and does two things per fleet — aggregate the period's usage onto
the draft invoice, and issue it once the period has closed. Split into a
coordinator and a per-tenant task like every other periodic job here: a beat
schedule is static and cannot iterate the tenant table, and running this once
globally would, under row-level security, match no rows and report success
(risk D2).

Safe to re-run. Drafting is idempotent — one invoice per fleet per period is a
database constraint, and usage rows are claimed by the invoice that billed them
— so a retried night does not bill a month twice.
"""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.core.celery_app import celery_app, fan_out_per_tenant, run_async_for_tenant
from app.core.database import SessionFactory
from app.core.logging import get_logger
from app.core.tenancy import active_tenant_id
from app.modules.billing.service import BillingService, period_for
from app.modules.enums import BillingInterval, InvoiceStatus
from app.modules.tenants.models import Plan, Tenant

logger = get_logger(__name__)


async def _roll_up(today: date | None = None) -> str:
    today = today or datetime.now(UTC).date()
    async with SessionFactory() as session:
        try:
            tenant = await session.get(Tenant, active_tenant_id())
            plan = (
                await session.get(Plan, tenant.plan_id)
                if tenant and tenant.plan_id
                else None
            )
            interval = plan.billing_interval if plan else BillingInterval.MONTHLY

            service = BillingService(session)
            current = await service.draft_for_period(period_for(today, interval))
            if current is None:
                await session.commit()
                return "not_billed"

            # Issue the *previous* period once it has closed, not the current
            # one: invoicing a period still in progress would bill a fleet for
            # usage it has not finished generating.
            closed = period_for(current.period_start - timedelta(days=1), interval)
            previous = await service.draft_for_period(closed)
            outcome = "drafted"
            if previous is not None and previous.status is InvoiceStatus.DRAFT:
                if previous.total_minor > 0:
                    await service.issue(previous)
                    outcome = f"issued:{previous.number}"

            # Dunning runs after issuing, so an invoice that has just gone out
            # is judged on its own due date rather than last period's.
            if await service.mark_overdue():
                outcome = f"{outcome}+past_due"

            await session.commit()
            return outcome
        except Exception:
            await session.rollback()
            raise


@celery_app.task(name="billing.roll_up_invoices", acks_late=True)
def roll_up_invoices() -> int:
    """Beat entry point: fan out one roll-up per fleet."""
    return fan_out_per_tenant("billing.roll_up_invoices_for_tenant")


@celery_app.task(name="billing.roll_up_invoices_for_tenant", acks_late=True)
def roll_up_invoices_for_tenant(tenant_id: str) -> str:
    outcome = run_async_for_tenant(tenant_id, _roll_up())
    logger.info("billing_roll_up_complete", tenant_id=tenant_id, outcome=outcome)
    return outcome
