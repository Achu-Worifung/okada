"""HTTP routes for stores and their catalog.

Two routers:

* ``seller_router`` (``/seller`` prefix, seller session) — a seller manages their
  own store profile and catalog.
* ``router`` (``/stores`` prefix, mobile user session) — customers browse open
  stores and their items.
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, File, UploadFile, status
from fastapi.responses import Response

from app.core.deps import PaginationDep
from app.core.images import sniff_media_type
from app.core.security import CurrentUserId
from app.modules.enums import StoreCategory
from app.modules.sellers.deps import CurrentSeller, MayOpenStore, StoreServiceDep
from app.modules.stores.schemas import (
    AttributeGroupRead,
    AttributeGroupUpdate,
    AttributeGroupWrite,
    AttributeRead,
    AttributeUpdate,
    AttributeWrite,
    StoreItemCreate,
    StoreItemRead,
    StoreItemUpdate,
    StorePause,
    StoreRead,
    StoreUpdate,
    StoreWithItemsRead,
)

# --- Seller-facing store + catalog management -----------------------------

seller_router = APIRouter(prefix="/seller", tags=["seller"])


@seller_router.get("/store", response_model=StoreRead)
async def get_store(account: CurrentSeller, service: StoreServiceDep) -> StoreRead:
    store = await service.get_for_seller(account.id)
    return StoreRead.model_validate(store)


@seller_router.put("/store", response_model=StoreRead)
async def update_store(
    payload: StoreUpdate,
    account: CurrentSeller,
    service: StoreServiceDep,
    may_open: MayOpenStore,
) -> StoreRead:
    store = await service.update_for_seller(account.id, payload, may_open=may_open)
    return StoreRead.model_validate(store)


@seller_router.post("/store/pause", response_model=StoreRead)
async def pause_store(
    payload: StorePause, account: CurrentSeller, service: StoreServiceDep
) -> StoreRead:
    """Stop taking orders until a time — by default, the next scheduled opening."""
    store = await service.pause_for_seller(account.id, payload)
    return StoreRead.model_validate(store)


@seller_router.post("/store/resume", response_model=StoreRead)
async def resume_store(
    account: CurrentSeller, service: StoreServiceDep
) -> StoreRead:
    """End a pause early, handing the schedule back the decision."""
    store = await service.resume_for_seller(account.id)
    return StoreRead.model_validate(store)


@seller_router.get("/items", response_model=list[StoreItemRead])
async def list_items(
    account: CurrentSeller, service: StoreServiceDep
) -> list[StoreItemRead]:
    items = await service.list_items_for_seller(account.id)
    return [StoreItemRead.model_validate(i) for i in items]


@seller_router.post(
    "/items", response_model=StoreItemRead, status_code=status.HTTP_201_CREATED
)
async def create_item(
    payload: StoreItemCreate, account: CurrentSeller, service: StoreServiceDep
) -> StoreItemRead:
    item = await service.create_item(account.id, payload)
    return StoreItemRead.model_validate(item)


@seller_router.put("/items/{item_id}", response_model=StoreItemRead)
async def update_item(
    item_id: uuid.UUID,
    payload: StoreItemUpdate,
    account: CurrentSeller,
    service: StoreServiceDep,
) -> StoreItemRead:
    item = await service.update_item(account.id, item_id, payload)
    return StoreItemRead.model_validate(item)


@seller_router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(
    item_id: uuid.UUID, account: CurrentSeller, service: StoreServiceDep
) -> None:
    await service.delete_item(account.id, item_id)


# --- Seller-facing attributes + groups -------------------------------------
#
# The reusable option sets an item's variants are generated from. Store-scoped:
# every route here resolves the caller's own store first.


@seller_router.get("/attributes", response_model=list[AttributeRead])
async def list_attributes(
    account: CurrentSeller, service: StoreServiceDep
) -> list[AttributeRead]:
    attributes = await service.list_attributes(account.id)
    return [AttributeRead.model_validate(a) for a in attributes]


@seller_router.post(
    "/attributes", response_model=AttributeRead, status_code=status.HTTP_201_CREATED
)
async def create_attribute(
    payload: AttributeWrite, account: CurrentSeller, service: StoreServiceDep
) -> AttributeRead:
    attribute = await service.create_attribute(account.id, payload)
    return AttributeRead.model_validate(attribute)


@seller_router.put("/attributes/{attribute_id}", response_model=AttributeRead)
async def update_attribute(
    attribute_id: uuid.UUID,
    payload: AttributeUpdate,
    account: CurrentSeller,
    service: StoreServiceDep,
) -> AttributeRead:
    attribute = await service.update_attribute(account.id, attribute_id, payload)
    return AttributeRead.model_validate(attribute)


@seller_router.delete(
    "/attributes/{attribute_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_attribute(
    attribute_id: uuid.UUID, account: CurrentSeller, service: StoreServiceDep
) -> None:
    await service.delete_attribute(account.id, attribute_id)


@seller_router.get("/attribute-groups", response_model=list[AttributeGroupRead])
async def list_attribute_groups(
    account: CurrentSeller, service: StoreServiceDep
) -> list[AttributeGroupRead]:
    groups = await service.list_attribute_groups(account.id)
    return [AttributeGroupRead.model_validate(g) for g in groups]


@seller_router.post(
    "/attribute-groups",
    response_model=AttributeGroupRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_attribute_group(
    payload: AttributeGroupWrite, account: CurrentSeller, service: StoreServiceDep
) -> AttributeGroupRead:
    group = await service.create_attribute_group(account.id, payload)
    return AttributeGroupRead.model_validate(group)


@seller_router.put(
    "/attribute-groups/{group_id}", response_model=AttributeGroupRead
)
async def update_attribute_group(
    group_id: uuid.UUID,
    payload: AttributeGroupUpdate,
    account: CurrentSeller,
    service: StoreServiceDep,
) -> AttributeGroupRead:
    group = await service.update_attribute_group(account.id, group_id, payload)
    return AttributeGroupRead.model_validate(group)


@seller_router.delete(
    "/attribute-groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_attribute_group(
    group_id: uuid.UUID, account: CurrentSeller, service: StoreServiceDep
) -> None:
    await service.delete_attribute_group(account.id, group_id)


# --- Seller-facing image uploads ------------------------------------------


@seller_router.put("/store/logo", response_model=StoreRead)
async def upload_store_logo(
    account: CurrentSeller,
    service: StoreServiceDep,
    file: Annotated[UploadFile, File()],
) -> StoreRead:
    """Upload (or replace) the store's square logo."""
    store = await service.set_logo(
        account.id, data=await file.read(), content_type=file.content_type
    )
    return StoreRead.model_validate(store)


@seller_router.put("/store/banner", response_model=StoreRead)
async def upload_store_banner(
    account: CurrentSeller,
    service: StoreServiceDep,
    file: Annotated[UploadFile, File()],
) -> StoreRead:
    """Upload (or replace) the store's wide cover banner."""
    store = await service.set_banner(
        account.id, data=await file.read(), content_type=file.content_type
    )
    return StoreRead.model_validate(store)


@seller_router.delete("/store/logo", response_model=StoreRead)
async def delete_store_logo(
    account: CurrentSeller, service: StoreServiceDep
) -> StoreRead:
    """Take the store's logo down. Idempotent — a store with no logo is fine."""
    store = await service.clear_logo(account.id)
    return StoreRead.model_validate(store)


@seller_router.delete("/store/banner", response_model=StoreRead)
async def delete_store_banner(
    account: CurrentSeller, service: StoreServiceDep
) -> StoreRead:
    """Take the store's cover image down. Idempotent, like the logo."""
    store = await service.clear_banner(account.id)
    return StoreRead.model_validate(store)


@seller_router.put("/items/{item_id}/photo", response_model=StoreItemRead)
async def upload_item_photo(
    item_id: uuid.UUID,
    account: CurrentSeller,
    service: StoreServiceDep,
    file: Annotated[UploadFile, File()],
) -> StoreItemRead:
    """Upload (or replace) a catalog item's photo."""
    item = await service.set_item_photo(
        account.id, item_id, data=await file.read(), content_type=file.content_type
    )
    return StoreItemRead.model_validate(item)


@seller_router.post(
    "/items/{item_id}/images",
    response_model=StoreItemRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_item_image(
    item_id: uuid.UUID,
    account: CurrentSeller,
    service: StoreServiceDep,
    file: Annotated[UploadFile, File()],
    set_id: uuid.UUID | None = None,
    label: str = "",
) -> StoreItemRead:
    """Add a photo to one of the item's sets.

    Omit ``set_id`` to start a new set with this photo; the response carries the
    set's new id, which the next upload for the same colour passes back.
    """
    item = await service.add_item_image(
        account.id,
        item_id,
        data=await file.read(),
        content_type=file.content_type,
        set_id=set_id,
        label=label,
    )
    return StoreItemRead.model_validate(item)


@seller_router.delete("/items/{item_id}/images/{image_id}", response_model=StoreItemRead)
async def delete_item_image(
    item_id: uuid.UUID,
    image_id: uuid.UUID,
    account: CurrentSeller,
    service: StoreServiceDep,
) -> StoreItemRead:
    item = await service.delete_item_image(account.id, item_id, image_id)
    return StoreItemRead.model_validate(item)


# --- Customer-facing browse -----------------------------------------------

router = APIRouter(prefix="/stores", tags=["stores"])


@router.get("", response_model=list[StoreRead])
async def list_stores(
    _user_id: CurrentUserId,
    service: StoreServiceDep,
    pagination: PaginationDep,
    region_id: uuid.UUID | None = None,
    category: StoreCategory | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> list[StoreRead]:
    """Open, deliverable stores for the shop screen.

    Optionally filtered by ``category`` and, when both ``lat`` and ``lng`` are
    given, sorted nearest-first instead of newest-first.
    """
    stores = await service.list_open_stores(
        region_id=region_id,
        category=category,
        lat=lat,
        lng=lng,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return [StoreRead.model_validate(s) for s in stores]


@router.get("/{store_id}", response_model=StoreWithItemsRead)
async def get_store_detail(
    store_id: uuid.UUID, _user_id: CurrentUserId, service: StoreServiceDep
) -> StoreWithItemsRead:
    store = await service.get_open_store(store_id)
    # Only surface available items to customers.
    available = [i for i in store.items if i.is_available]
    payload = StoreWithItemsRead.model_validate(store)
    payload.items = [StoreItemRead.model_validate(i) for i in available]
    return payload


@router.get("/{store_id}/items", response_model=list[StoreItemRead])
async def list_store_items(
    store_id: uuid.UUID, _user_id: CurrentUserId, service: StoreServiceDep
) -> list[StoreItemRead]:
    await service.get_open_store(store_id)  # 404s a closed/unknown store
    items = await service.list_available_items(store_id)
    return [StoreItemRead.model_validate(i) for i in items]


# --- Public image serving -------------------------------------------------
#
# Store logos, banners and item photos are public browse content, so these GET
# routes take no session — that is what lets the mobile app's Image.network and
# the web dashboard's <img> fetch them with no token. The bytes flow back
# through the same storage seam that stored them (Spaces/Azure/local).


@router.get("/{store_id}/logo")
async def get_store_logo(store_id: uuid.UUID, service: StoreServiceDep) -> Response:
    data = await service.load_store_logo(store_id)
    return Response(content=data, media_type=sniff_media_type(data))


@router.get("/{store_id}/banner")
async def get_store_banner(store_id: uuid.UUID, service: StoreServiceDep) -> Response:
    data = await service.load_store_banner(store_id)
    return Response(content=data, media_type=sniff_media_type(data))


@router.get("/items/{item_id}/photo")
async def get_item_photo(item_id: uuid.UUID, service: StoreServiceDep) -> Response:
    data = await service.load_item_photo(item_id)
    return Response(content=data, media_type=sniff_media_type(data))


# Keyed by image rather than by item: a gallery photo is one of many, and the id
# is what the item payload hands the client for each.
@router.get("/items/images/{image_id}")
async def get_item_image(image_id: uuid.UUID, service: StoreServiceDep) -> Response:
    data = await service.load_item_image(image_id)
    return Response(content=data, media_type=sniff_media_type(data))
