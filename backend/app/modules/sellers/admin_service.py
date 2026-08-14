"""Admin-console operations over sellers and their stores.

Kept separate from the self-serve :class:`SellerService` — these are operator
actions (list everyone, change a seller's email, suspend a store) behind the
admin key, not a seller acting on their own account.
"""
from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.modules.orders.models import Order
from app.modules.sellers.admin_schemas import (
    AdminEmailChange,
    AdminSellerDetail,
    AdminSellerOrder,
    AdminSellerPage,
    AdminSellerRow,
)
from app.modules.sellers.models import SellerAccount
from app.modules.sellers.schemas import normalise_email
from app.modules.stores.models import Store, StoreItem


class AdminSellerService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_sellers(
        self, *, query: str | None, limit: int, offset: int
    ) -> AdminSellerPage:
        base = select(SellerAccount, Store).outerjoin(
            Store, Store.seller_id == SellerAccount.id
        )
        if query:
            like = f"%{query.strip()}%"
            base = base.where(
                SellerAccount.email.ilike(like) | Store.name.ilike(like)
            )
        total = await self._session.scalar(
            select(func.count()).select_from(base.subquery())
        )
        rows = (
            await self._session.execute(
                base.order_by(SellerAccount.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
        return AdminSellerPage(
            total=int(total or 0),
            items=[self._row(s, store) for s, store in rows],
        )

    async def get_seller(self, seller_id: uuid.UUID) -> AdminSellerDetail:
        seller, store = await self._load(seller_id)
        item_count = 0
        recent: list[AdminSellerOrder] = []
        if store is not None:
            item_count = int(
                await self._session.scalar(
                    select(func.count(StoreItem.id)).where(
                        StoreItem.store_id == store.id
                    )
                )
                or 0
            )
            orders = (
                await self._session.execute(
                    select(Order)
                    .where(Order.store_id == store.id)
                    .order_by(Order.created_at.desc())
                    .limit(10)
                )
            ).scalars().all()
            recent = [
                AdminSellerOrder(
                    id=o.id,
                    status=o.status.value,
                    total=o.total,
                    created_at=o.created_at,
                )
                for o in orders
            ]
        row = self._row(seller, store)
        return AdminSellerDetail(
            **row.model_dump(),
            description=store.description if store else None,
            address=store.address if store else None,
            item_count=item_count,
            recent_orders=recent,
        )

    async def change_email(
        self, seller_id: uuid.UUID, payload: AdminEmailChange
    ) -> AdminSellerRow:
        seller, store = await self._load(seller_id)
        email = normalise_email(payload.email)
        if email != seller.email:
            existing = await self._session.scalar(
                select(SellerAccount.id).where(SellerAccount.email == email)
            )
            if existing is not None:
                raise ConflictError("An account with that email already exists.")
            seller.email = email
        return self._row(seller, store)

    async def set_seller_suspended(
        self, seller_id: uuid.UUID, suspended: bool
    ) -> AdminSellerRow:
        seller, store = await self._load(seller_id)
        seller.is_suspended = suspended
        return self._row(seller, store)

    async def set_store_suspended(
        self, seller_id: uuid.UUID, suspended: bool
    ) -> AdminSellerRow:
        seller, store = await self._load(seller_id)
        if store is None:
            raise NotFoundError("This seller has no store.")
        store.is_suspended = suspended
        return self._row(seller, store)

    # -- internals --------------------------------------------------------

    async def _load(
        self, seller_id: uuid.UUID
    ) -> tuple[SellerAccount, Store | None]:
        row = (
            await self._session.execute(
                select(SellerAccount, Store)
                .outerjoin(Store, Store.seller_id == SellerAccount.id)
                .where(SellerAccount.id == seller_id)
            )
        ).first()
        if row is None:
            raise NotFoundError("Seller not found.")
        return row[0], row[1]

    @staticmethod
    def _row(seller: SellerAccount, store: Store | None) -> AdminSellerRow:
        return AdminSellerRow(
            id=seller.id,
            email=seller.email,
            phone=seller.phone,
            is_suspended=seller.is_suspended,
            store_id=store.id if store else None,
            store_name=store.name if store else None,
            category=store.category if store else None,
            # What the operator wants from this column is "can a customer order
            # from them right now", so it follows the opening hours rather than
            # the seller's master switch.
            is_open=store.is_open_now if store else False,
            store_suspended=store.is_suspended if store else False,
            rating_avg=store.rating_avg if store else 0.0,
            rating_count=store.rating_count if store else 0,
            created_at=seller.created_at,
            last_login_at=seller.last_login_at,
        )
