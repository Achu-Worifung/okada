"""Data access for orders."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.repository import BaseRepository
from app.modules.enums import OrderStatus
from app.modules.orders.models import Order


class OrderRepository(BaseRepository[Order]):
    model = Order

    _EAGER = (
        selectinload(Order.items),
        selectinload(Order.events),
        # Load the spawned delivery so the order's effective (live) status can be
        # derived without a lazy load during serialization.
        selectinload(Order.delivery),
    )

    async def get_full(self, order_id: uuid.UUID) -> Order | None:
        result = await self.session.execute(
            select(Order).where(Order.id == order_id).options(*self._EAGER)
        )
        return result.scalar_one_or_none()

    async def list_for_customer(
        self, customer_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> list[Order]:
        result = await self.session.execute(
            select(Order)
            .where(Order.customer_id == customer_id)
            .options(*self._EAGER)
            .order_by(Order.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        status: OrderStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Order]:
        stmt = select(Order).where(Order.store_id == store_id)
        if status is not None:
            stmt = stmt.where(Order.status == status)
        stmt = (
            stmt.options(*self._EAGER)
            .order_by(Order.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
