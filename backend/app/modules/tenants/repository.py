"""Data access for tenants and plans."""
from __future__ import annotations

import uuid

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.tenants.models import Plan, Tenant


class TenantRepository(BaseRepository[Tenant]):
    model = Tenant

    async def get_by_slug(self, slug: str) -> Tenant | None:
        """The tenant a console subdomain names.

        The lookup behind every console request, which is why ``slug`` is
        indexed and unique.
        """
        result = await self.session.execute(
            select(Tenant).where(Tenant.slug == slug)
        )
        return result.scalar_one_or_none()

    async def list_active(self) -> list[Tenant]:
        """Every tenant a background task should run for.

        Celery beat fans out per tenant rather than running once globally: with
        row-level security on and no tenant set, a task's queries match nothing
        and it succeeds having done no work at all (risk D2).
        """
        result = await self.session.execute(select(Tenant).order_by(Tenant.slug))
        return list(result.scalars().all())


class PlanRepository(BaseRepository[Plan]):
    model = Plan

    async def get_for_tenant(self, tenant: Tenant) -> Plan | None:
        if tenant.plan_id is None:
            return None
        return await self.session.get(Plan, tenant.plan_id)

    async def list_public(self) -> list[Plan]:
        """The price list. Excludes design-partner and legacy plans."""
        result = await self.session.execute(
            select(Plan).where(Plan.is_public.is_(True)).order_by(Plan.price_minor)
        )
        return list(result.scalars().all())

    async def get(self, entity_id: uuid.UUID) -> Plan | None:
        return await self.session.get(Plan, entity_id)
