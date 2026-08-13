"""Store + catalog orchestration.

Seller-facing methods enforce ownership by store id (a seller only ever touches
their own store and its items); customer-facing methods only ever return open,
deliverable stores.
"""
from __future__ import annotations

import uuid

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from app.core.images import check_upload_size, image_extension
from app.core.storage import FileStorage
from app.modules.enums import StoreCategory
from app.modules.stores.models import Store, StoreItem
from app.modules.stores.repository import StoreItemRepository, StoreRepository
from app.modules.stores.schemas import (
    StoreItemCreate,
    StoreItemUpdate,
    StoreUpdate,
)


class StoreService:
    def __init__(
        self,
        *,
        stores: StoreRepository,
        items: StoreItemRepository,
        storage: FileStorage | None = None,
        max_upload_bytes: int = 0,
    ) -> None:
        self._stores = stores
        self._items = items
        self._storage = storage
        self._max_upload_bytes = max_upload_bytes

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
        for field in ("name", "description", "category", "address", "lat", "lng", "region_id"):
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

    # -- seller: images ---------------------------------------------------
    #
    # Logo/banner/photo bytes go through the same storage seam rider documents
    # and proof photos use; the column holds the returned backend-agnostic key,
    # served back publicly by the store image routes.

    async def set_logo(
        self, seller_id: uuid.UUID, *, data: bytes, content_type: str | None
    ) -> Store:
        store = await self.get_for_seller(seller_id)
        store.logo_path = await self._save_image(
            data=data, content_type=content_type, prefix=f"stores/{store.id}/logo"
        )
        return store

    async def set_banner(
        self, seller_id: uuid.UUID, *, data: bytes, content_type: str | None
    ) -> Store:
        store = await self.get_for_seller(seller_id)
        store.banner_path = await self._save_image(
            data=data, content_type=content_type, prefix=f"stores/{store.id}/banner"
        )
        return store

    async def set_item_photo(
        self,
        seller_id: uuid.UUID,
        item_id: uuid.UUID,
        *,
        data: bytes,
        content_type: str | None,
    ) -> StoreItem:
        item = await self._owned_item(seller_id, item_id)
        item.photo_path = await self._save_image(
            data=data, content_type=content_type, prefix=f"store_items/{item_id}/photo"
        )
        return item

    async def _save_image(
        self, *, data: bytes, content_type: str | None, prefix: str
    ) -> str:
        if self._storage is None:
            raise ConflictError("File storage is not configured.")
        check_upload_size(data, self._max_upload_bytes)
        ext = image_extension(content_type, data)
        return await self._storage.save(key=f"{prefix}{ext}", data=data)

    # -- customer: images -------------------------------------------------

    async def load_store_logo(self, store_id: uuid.UUID) -> bytes:
        store = await self._stores.get(store_id)
        if store is None:
            raise NotFoundError("Store not found.")
        return await self._load_image(store.logo_path)

    async def load_store_banner(self, store_id: uuid.UUID) -> bytes:
        store = await self._stores.get(store_id)
        if store is None:
            raise NotFoundError("Store not found.")
        return await self._load_image(store.banner_path)

    async def load_item_photo(self, item_id: uuid.UUID) -> bytes:
        item = await self._items.get(item_id)
        if item is None:
            raise NotFoundError("Item not found.")
        return await self._load_image(item.photo_path)

    async def _load_image(self, path: str | None) -> bytes:
        if self._storage is None or path is None:
            raise NotFoundError("No image set.")
        return await self._storage.load(path)

    # -- customer: browse -------------------------------------------------

    async def list_open_stores(
        self,
        *,
        region_id: uuid.UUID | None = None,
        category: StoreCategory | None = None,
        lat: float | None = None,
        lng: float | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Store]:
        """Open stores for browse. Sorted by distance when a location is given
        (both lat and lng), else newest-first."""
        if lat is not None and lng is not None:
            return await self._stores.list_open_near(
                lat=lat,
                lng=lng,
                region_id=region_id,
                category=category,
                limit=limit,
                offset=offset,
            )
        return await self._stores.list_open(
            region_id=region_id, category=category, limit=limit, offset=offset
        )

    async def get_open_store(self, store_id: uuid.UUID) -> Store:
        store = await self._stores.get_with_items(store_id)
        if store is None or not store.is_open or store.is_suspended:
            raise NotFoundError("Store not found.")
        return store

    async def list_available_items(self, store_id: uuid.UUID) -> list[StoreItem]:
        # Reachable only for an open store (the router resolves the store first).
        return await self._items.list_for_store(store_id, available_only=True)
