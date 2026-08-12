"""Store + catalog orchestration.

Seller-facing methods enforce ownership by store id (a seller only ever touches
their own store and its items); customer-facing methods only ever return open,
deliverable stores.
"""
from __future__ import annotations

import uuid

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.modules.stores.models import Store, StoreItem
from app.modules.stores.repository import StoreItemRepository, StoreRepository
from app.modules.stores.schemas import (
    StoreItemCreate,
    StoreItemUpdate,
    StoreUpdate,
)


class StoreService:
    def __init__(
        self, *, stores: StoreRepository, items: StoreItemRepository
    ) -> None:
        self._stores = stores
        self._items = items

    # -- seller: store profile -------------------------------------------

    async def create_for_seller(self, seller_id: uuid.UUID, *, name: str) -> Store:
        """Create the seller's store at signup. One per account."""
        return await self._stores.add(Store(seller_id=seller_id, name=name))

    async def get_for_seller(self, seller_id: uuid.UUID) -> Store:
        store = await self._stores.get_for_seller(seller_id)
        if store is None:
            raise NotFoundError("No store found for this account.")
        return store

    async def update_for_seller(
        self, seller_id: uuid.UUID, payload: StoreUpdate, *, may_open: bool = True
    ) -> Store:
        """Apply a profile edit.

        ``may_open`` is a permission the caller computes — today, whether the
        seller has confirmed their email. It is passed in rather than looked up
        so this service stays about stores: everything else on the store
        (pickup point, name, catalog) is editable while that is outstanding, and
        only becoming visible to customers waits on it.
        """
        store = await self.get_for_seller(seller_id)
        data = payload.model_dump(exclude_unset=True)
        # Apply location/profile fields first so the deliverable check below sees
        # the new state, then guard the open toggle.
        for field in ("name", "description", "address", "lat", "lng", "region_id"):
            if field in data:
                setattr(store, field, data[field])
        if data.get("is_open"):
            if not may_open:
                raise ForbiddenError(
                    "Confirm your email before opening the store to customers. "
                    "Check your inbox for the link, or send yourself a new one."
                )
            if not store.is_deliverable:
                raise ValidationError(
                    "Add your store's pickup location before opening for orders."
                )
            store.is_open = True
        elif "is_open" in data:
            store.is_open = data["is_open"]
        return store

    # -- seller: catalog --------------------------------------------------

    async def list_items_for_seller(self, seller_id: uuid.UUID) -> list[StoreItem]:
        store = await self.get_for_seller(seller_id)
        return await self._items.list_for_store(store.id)

    async def create_item(
        self, seller_id: uuid.UUID, payload: StoreItemCreate
    ) -> StoreItem:
        store = await self.get_for_seller(seller_id)
        return await self._items.add(
            StoreItem(store_id=store.id, **payload.model_dump())
        )

    async def update_item(
        self, seller_id: uuid.UUID, item_id: uuid.UUID, payload: StoreItemUpdate
    ) -> StoreItem:
        item = await self._owned_item(seller_id, item_id)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(item, field, value)
        return item

    async def delete_item(self, seller_id: uuid.UUID, item_id: uuid.UUID) -> None:
        item = await self._owned_item(seller_id, item_id)
        await self._items.delete(item)

    async def _owned_item(
        self, seller_id: uuid.UUID, item_id: uuid.UUID
    ) -> StoreItem:
        store = await self.get_for_seller(seller_id)
        item = await self._items.get_for_store(item_id, store.id)
        if item is None:
            # 404 rather than 403: an item on someone else's store should not be
            # confirmed to exist.
            raise NotFoundError("Item not found.")
        return item

    # -- customer: browse -------------------------------------------------

    async def list_open_stores(
        self,
        *,
        region_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Store]:
        return await self._stores.list_open(
            region_id=region_id, limit=limit, offset=offset
        )

    async def get_open_store(self, store_id: uuid.UUID) -> Store:
        store = await self._stores.get_with_items(store_id)
        if store is None or not store.is_open:
            raise NotFoundError("Store not found.")
        return store

    async def list_available_items(self, store_id: uuid.UUID) -> list[StoreItem]:
        # Reachable only for an open store (the router resolves the store first).
        return await self._items.list_for_store(store_id, available_only=True)
