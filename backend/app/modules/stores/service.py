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

# The module, not its functions: see the note on the same import in models.py.
from app.modules.stores import hours as opening_hours
from app.modules.stores.hours import Window, normalize
from app.modules.stores.models import (
    Store,
    StoreAttribute,
    StoreAttributeGroup,
    StoreItem,
    StoreItemImage,
    StoreItemImageSet,
    StoreItemVariant,
    StoreOpeningHours,
)
from app.modules.stores.repository import (
    StoreAttributeGroupRepository,
    StoreAttributeRepository,
    StoreItemImageSetRepository,
    StoreItemRepository,
    StoreItemVariantRepository,
    StoreRepository,
)
from app.modules.stores.schemas import (
    AttributeGroupUpdate,
    AttributeGroupWrite,
    AttributeUpdate,
    AttributeWrite,
    ItemImageSetWrite,
    OpeningHoursWrite,
    StoreItemCreate,
    StoreItemUpdate,
    StorePause,
    StoreUpdate,
    VariantWrite,
)

#: The longest a "back soon" pause may run. Past this it is not a pause, it is
#: a closed store — and the seller should say so with the open switch rather
#: than leave customers reading a promise to return.
MAX_PAUSE_DAYS = 30


class StoreService:
    def __init__(
        self,
        *,
        stores: StoreRepository,
        items: StoreItemRepository,
        attributes: StoreAttributeRepository,
        groups: StoreAttributeGroupRepository,
        variants: StoreItemVariantRepository,
        image_sets: StoreItemImageSetRepository,
        storage: FileStorage | None = None,
        max_upload_bytes: int = 0,
    ) -> None:
        self._stores = stores
        self._items = items
        self._attributes = attributes
        self._groups = groups
        self._variants = variants
        self._image_sets = image_sets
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
        if payload.hours is not None:
            self._replace_hours(store, payload.hours)
        if "hours_enabled" in data:
            if data["hours_enabled"] and not store.hours:
                raise ValidationError(
                    "Add the times you're open before letting the schedule "
                    "decide — with nothing in it, the store would never open."
                )
            store.hours_enabled = data["hours_enabled"]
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
            # Opening by hand is the clearest possible "I'm back", so it ends a
            # pause rather than being silently overruled by one.
            store.closed_until = None
        elif "is_open" in data:
            store.is_open = data["is_open"]
        return store

    def _replace_hours(self, store: Store, windows: list[OpeningHoursWrite]) -> None:
        """Swap the store's whole week for ``windows``, tidied.

        Normalizing on the way in (see :mod:`app.modules.stores.hours`) is what
        keeps every reader simple: what is stored never overlaps and never
        crosses midnight, so "open now?" is one comparison per row.
        """
        tidy = normalize([Window(w.weekday, *w.minutes) for w in windows])
        store.hours = [
            StoreOpeningHours(
                weekday=w.weekday, opens_at=w.opens_at, closes_at=w.closes_at
            )
            for w in tidy
        ]

    async def pause_for_seller(self, seller_id: uuid.UUID, payload: StorePause) -> Store:
        """Stop taking orders for a while — sold out, short-staffed, a wedding.

        Unlike closing the store, this expires on its own, which is the whole
        point: the seller cannot forget to switch it back on.
        """
        store = await self.get_for_seller(seller_id)
        if not store.is_open:
            raise ValidationError("Your store is already closed to customers.")

        now = opening_hours.local_now()
        until = payload.until
        if until is None:
            if not store.hours_enabled:
                raise ValidationError(
                    "Say when you'll be back, or set your opening hours so the "
                    "store can reopen itself."
                )
            # Skip past the rest of today's service, then reopen at the next
            # opening the schedule has — usually tomorrow morning.
            anchor = opening_hours.next_close_at(store.schedule, now) or now
            until = opening_hours.next_open_at(store.schedule, anchor)
            if until is None:
                raise ValidationError(
                    "Your opening hours are empty, so there is nothing to "
                    "reopen at. Add them first, or say when you'll be back."
                )
        if until <= now:
            raise ValidationError("Pick a time in the future to reopen.")
        if (until - now).days >= MAX_PAUSE_DAYS:
            raise ValidationError(
                f"A pause can run for up to {MAX_PAUSE_DAYS} days. To stop for "
                "longer, close the store instead."
            )

        store.closed_until = until
        return store

    async def resume_for_seller(self, seller_id: uuid.UUID) -> Store:
        """End a pause early — back sooner than expected."""
        store = await self.get_for_seller(seller_id)
        store.closed_until = None
        return store

    # -- seller: catalog --------------------------------------------------

    async def list_items_for_seller(self, seller_id: uuid.UUID) -> list[StoreItem]:
        store = await self.get_for_seller(seller_id)
        return await self._items.list_for_store(store.id)

    async def create_item(
        self, seller_id: uuid.UUID, payload: StoreItemCreate
    ) -> StoreItem:
        store = await self.get_for_seller(seller_id)
        data = payload.model_dump(exclude={"attribute_selection", "variants", "stock"})
        # The empty collections are not decoration: they mark the relationships
        # *loaded* on a brand-new row. Without them the flush inside add() makes
        # the item persistent with nothing loaded, and the first read of
        # ``item.variants`` — which happens while FastAPI serializes the
        # response, outside the greenlet — tries to go back to the database.
        item = StoreItem(
            store_id=store.id,
            variants=[],
            image_sets=[],
            attribute_selection=[
                entry.model_dump(mode="json")
                for entry in payload.attribute_selection
            ],
            **data,
        )
        if payload.variants:
            self._apply_variants(item, payload.variants)
        if payload.stock is not None:
            self._set_flat_stock(item, payload.stock)
        return await self._items.add(item)

    async def update_item(
        self, seller_id: uuid.UUID, item_id: uuid.UUID, payload: StoreItemUpdate
    ) -> StoreItem:
        item = await self._owned_item(seller_id, item_id)
        data = payload.model_dump(
            exclude_unset=True,
            exclude={"attribute_selection", "variants", "image_sets", "stock"},
        )
        for field, value in data.items():
            setattr(item, field, value)

        # Order matters: image sets are reconciled before variants, because a
        # variant may point at a set this same request is creating.
        if payload.image_sets is not None:
            self._apply_image_sets(item, payload.image_sets)
        if payload.attribute_selection is not None:
            item.attribute_selection = [
                entry.model_dump(mode="json")
                for entry in payload.attribute_selection
            ]
        if payload.variants is not None:
            self._apply_variants(item, payload.variants)
        # Read from the fields *set* rather than the value: an explicit null here
        # means "stop counting", which is a different request from omitting it.
        if "stock" in payload.model_fields_set:
            self._set_flat_stock(item, payload.stock)
        elif item.stock_variant is not None:
            # A plain re-price of a flat item still has to move the counter's
            # price, since that is the one anyone is actually charged.
            item.stock_variant.price = item.price
        if payload.variants is not None or "stock" in payload.model_fields_set:
            # Flush so rows added just now carry the ids the response returns —
            # the editor matches what it sent against them.
            await self._items.session.flush()
        return item

    # -- seller: the variant matrix ---------------------------------------

    #: SKU for the row a flat item's stock is counted on. Fixed, because there
    #: is only ever one and no seller types it — it is not on a packing list
    #: next to real SKUs, it is the item itself.
    _STOCK_SKU = "__stock__"

    def _set_flat_stock(self, item: StoreItem, stock: int | None) -> None:
        """Start, change or stop counting a flat item's stock.

        Counting materializes the single optionless variant described in
        :mod:`~app.modules.stores.models`; stopping deletes it again, which is
        safe because an order's ``variant_id`` is ``SET NULL`` and restocking
        already tolerates a variant that has gone.

        The counter's price mirrors the item's, so the one number the seller
        edits is the one a customer is charged.
        """
        if item.has_options:
            raise ValidationError(
                "This item is counted per option. Set the stock on each one "
                "instead of on the item."
            )

        existing = item.stock_variant
        if stock is None:
            if existing is not None:
                item.variants.remove(existing)
            return
        if existing is None:
            # Appended rather than given an item_id, for the same reason as in
            # _apply_variants: it works while the item is still unsaved.
            existing = StoreItemVariant(
                sku=self._STOCK_SKU, option_values={}, is_default=True, position=0
            )
            item.variants.append(existing)
        existing.price = item.price
        existing.stock = stock
        existing.is_active = True

    def _apply_variants(
        self, item: StoreItem, wanted: list[VariantWrite]
    ) -> None:
        """Make the item's variants match what the editor sent.

        Reconciled *by SKU* rather than by wiping and re-inserting. A seller who
        adds one colour to a shirt re-sends the whole matrix, and rebuilding it
        would hand every surviving combination a new id — orphaning the orders
        that reference them and resetting stock counts that were never edited.
        Matching on the SKU keeps a row that still exists the same row.

        A flat item's stock counter is not part of the matrix and is left to
        :meth:`_set_flat_stock`, which is why an empty matrix — what the editor
        sends on every save of a flat item — leaves it standing. An item that
        has just gained real options has nothing to count on it, so those do
        take it away.
        """
        skus = [variant.sku for variant in wanted]
        duplicate = next(
            (sku for sku in skus if skus.count(sku) > 1), None
        )
        if duplicate is not None:
            raise ValidationError(
                f"Two variants share the SKU “{duplicate}”. Each combination "
                "needs its own."
            )

        # Only sets that already exist can be referenced: one created in this
        # same request has no id yet (it is assigned at flush), and the editor
        # gets ids back from the photo upload before it assigns any variant to a
        # set anyway.
        set_ids = {image_set.id for image_set in item.image_sets if image_set.id}
        # The stock counter is in here too. It is not part of the matrix, but a
        # row arriving on its SKU has to *become* that row rather than race it:
        # a delete and an insert in one flush are ordered insert-first and trip
        # the (item, sku) unique constraint.
        existing = {variant.sku: variant for variant in item.variants}

        for position, incoming in enumerate(wanted):
            if incoming.image_set_id is not None and incoming.image_set_id not in set_ids:
                raise ValidationError(
                    "A variant points at photos that don't belong to this item."
                )
            variant = existing.get(incoming.sku)
            if variant is None:
                # Appended rather than given an item_id: the relationship fills
                # the foreign key at flush, which is the only thing that works
                # while the item itself is still unsaved (the create path).
                variant = StoreItemVariant(sku=incoming.sku)
                item.variants.append(variant)
            variant.option_values = dict(incoming.option_values)
            variant.price = incoming.price
            variant.stock = incoming.stock
            variant.is_active = incoming.is_active
            # Everything the matrix carries is a real combination, including a
            # row that used to be the flat counter and matched by SKU.
            variant.is_default = False
            variant.image_set_id = incoming.image_set_id
            variant.position = position

        # Whatever the editor no longer lists is gone; delete-orphan on the
        # relationship turns each removal into a DELETE. Safe to key on the SKU
        # because it was just proven unique across the incoming matrix.
        wanted_skus = set(skus)
        for variant in list(item.variants):
            if variant.sku in wanted_skus:
                continue
            # A stock counter survives the empty matrix the editor sends on
            # every save of a flat item — recreating it would hand it a new id
            # and cut every past order's line loose from it. Real options leave
            # it with nothing to count, so those do take it away.
            if variant.is_default and not wanted:
                continue
            item.variants.remove(variant)

    def _apply_image_sets(
        self, item: StoreItem, wanted: list[ItemImageSetWrite]
    ) -> None:
        """Relabel/reorder the item's photo sets, creating and removing as asked.

        Photos themselves are never touched here — a set that survives keeps its
        images, and one that is dropped takes its images with it (cascade), while
        variants that pointed at it are left pointing at nothing rather than
        being deleted (SET NULL).
        """
        existing = {image_set.id: image_set for image_set in item.image_sets}
        kept: set[uuid.UUID] = set()

        for position, incoming in enumerate(wanted):
            if incoming.id is None:
                item.image_sets.append(
                    StoreItemImageSet(
                        label=incoming.label, position=position, images=[]
                    )
                )
                continue
            image_set = existing.get(incoming.id)
            if image_set is None:
                raise ValidationError(
                    "Those photos don't belong to this item."
                )
            image_set.label = incoming.label
            image_set.position = position
            kept.add(image_set.id)

        for image_set in list(item.image_sets):
            if image_set.id is not None and image_set.id not in kept:
                # Detach before the delete so no variant is left holding a stale
                # id in this session's identity map.
                for variant in item.variants:
                    if variant.image_set_id == image_set.id:
                        variant.image_set_id = None
                item.image_sets.remove(image_set)

    # -- seller: attributes ------------------------------------------------

    async def list_attributes(self, seller_id: uuid.UUID) -> list[StoreAttribute]:
        store = await self.get_for_seller(seller_id)
        return await self._attributes.list_for_store(store.id)

    async def create_attribute(
        self, seller_id: uuid.UUID, payload: AttributeWrite
    ) -> StoreAttribute:
        store = await self.get_for_seller(seller_id)
        if await self._attributes.get_by_name(store.id, payload.name) is not None:
            raise ConflictError(f"You already have an attribute called “{payload.name}”.")
        return await self._attributes.add(
            StoreAttribute(
                store_id=store.id,
                name=payload.name,
                type=payload.type,
                options=list(payload.options),
            )
        )

    async def update_attribute(
        self,
        seller_id: uuid.UUID,
        attribute_id: uuid.UUID,
        payload: AttributeUpdate,
    ) -> StoreAttribute:
        store = await self.get_for_seller(seller_id)
        attribute = await self._attributes.get_for_store(attribute_id, store.id)
        if attribute is None:
            raise NotFoundError("Attribute not found.")

        data = payload.model_dump(exclude_unset=True)
        if "name" in data and data["name"] != attribute.name:
            clash = await self._attributes.get_by_name(store.id, data["name"])
            if clash is not None:
                raise ConflictError(
                    f"You already have an attribute called “{data['name']}”."
                )
        for field, value in data.items():
            setattr(attribute, field, value)
        return attribute

    async def delete_attribute(
        self, seller_id: uuid.UUID, attribute_id: uuid.UUID
    ) -> None:
        """Remove an attribute and detach it from every group.

        Items are deliberately untouched. Each item stored a *snapshot* of the
        values it was built from, so a shirt that comes in S/M/L keeps coming in
        S/M/L after the shop retires its "Size" list — deleting the definition
        must not silently unpublish stock a customer can order.
        """
        store = await self.get_for_seller(seller_id)
        attribute = await self._attributes.get_for_store(attribute_id, store.id)
        if attribute is None:
            raise NotFoundError("Attribute not found.")
        await self._attributes.delete(attribute)

    # -- seller: attribute groups ------------------------------------------

    async def list_attribute_groups(
        self, seller_id: uuid.UUID
    ) -> list[StoreAttributeGroup]:
        store = await self.get_for_seller(seller_id)
        return await self._groups.list_for_store(store.id)

    async def create_attribute_group(
        self, seller_id: uuid.UUID, payload: AttributeGroupWrite
    ) -> StoreAttributeGroup:
        store = await self.get_for_seller(seller_id)
        if await self._groups.get_by_name(store.id, payload.name) is not None:
            raise ConflictError(f"You already have a group called “{payload.name}”.")
        group = StoreAttributeGroup(store_id=store.id, name=payload.name)
        group.attributes = await self._resolve_attributes(
            store.id, payload.attribute_ids
        )
        return await self._groups.add(group)

    async def update_attribute_group(
        self,
        seller_id: uuid.UUID,
        group_id: uuid.UUID,
        payload: AttributeGroupUpdate,
    ) -> StoreAttributeGroup:
        store = await self.get_for_seller(seller_id)
        group = await self._groups.get_for_store(group_id, store.id)
        if group is None:
            raise NotFoundError("Group not found.")

        if payload.name is not None and payload.name != group.name:
            if await self._groups.get_by_name(store.id, payload.name) is not None:
                raise ConflictError(
                    f"You already have a group called “{payload.name}”."
                )
            group.name = payload.name
        if payload.attribute_ids is not None:
            group.attributes = await self._resolve_attributes(
                store.id, payload.attribute_ids
            )
        return group

    async def delete_attribute_group(
        self, seller_id: uuid.UUID, group_id: uuid.UUID
    ) -> None:
        store = await self.get_for_seller(seller_id)
        group = await self._groups.get_for_store(group_id, store.id)
        if group is None:
            raise NotFoundError("Group not found.")
        await self._groups.delete(group)

    async def _resolve_attributes(
        self, store_id: uuid.UUID, ids: list[uuid.UUID]
    ) -> list[StoreAttribute]:
        """Turn ids into this store's attributes, refusing any that aren't."""
        found = await self._attributes.list_by_ids(store_id, ids)
        if len(found) != len(set(ids)):
            raise ValidationError("That group includes an attribute you don't have.")
        return found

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

    async def clear_logo(self, seller_id: uuid.UUID) -> Store:
        """Take the logo off the storefront.

        The stored blob is left where it is, the same way `delete_item_image`
        leaves a retired photo behind: detaching the reference is what the
        seller asked for, and the serve route already 404s on a null path.
        """
        store = await self.get_for_seller(seller_id)
        store.logo_path = None
        return store

    async def clear_banner(self, seller_id: uuid.UUID) -> Store:
        """Take the cover image off the storefront. See `clear_logo`."""
        store = await self.get_for_seller(seller_id)
        store.banner_path = None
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

    async def add_item_image(
        self,
        seller_id: uuid.UUID,
        item_id: uuid.UUID,
        *,
        data: bytes,
        content_type: str | None,
        set_id: uuid.UUID | None = None,
        label: str = "",
    ) -> StoreItem:
        """Add a photo to one of the item's sets, creating the set if needed.

        ``set_id`` omitted means "start a new set with this photo" — which is
        what the first upload for a colour does, and why the seller never has to
        create an empty set before they have anything to put in it.
        """
        item = await self._owned_item(seller_id, item_id)

        if set_id is None:
            image_set = StoreItemImageSet(
                item_id=item.id,
                label=label,
                position=len(item.image_sets),
                # Marks the collection loaded before the flush below makes the
                # row persistent — otherwise appending the photo would send
                # SQLAlchemy back to the database to fetch photos that a set
                # created one line ago cannot have.
                images=[],
            )
            item.image_sets.append(image_set)
            # Flush so the new set (and the image about to reference it) has an
            # id the response can hand back for the next upload.
            await self._image_sets.add(image_set)
        else:
            image_set = await self._image_sets.get_for_item(set_id, item.id)
            if image_set is None:
                raise NotFoundError("Those photos don't belong to this item.")

        path = await self._save_image(
            data=data,
            content_type=content_type,
            prefix=f"store_items/{item_id}/images/{uuid.uuid4().hex}",
        )
        image_set.images.append(
            StoreItemImage(path=path, position=len(image_set.images))
        )
        return await self._reloaded(item)

    async def delete_item_image(
        self, seller_id: uuid.UUID, item_id: uuid.UUID, image_id: uuid.UUID
    ) -> StoreItem:
        """Remove one photo. The set survives, even when it empties — the seller
        is usually replacing a shot, not retiring the colour."""
        item = await self._owned_item(seller_id, item_id)
        for image_set in item.image_sets:
            for image in image_set.images:
                if image.id == image_id:
                    image_set.images.remove(image)
                    return await self._reloaded(item)
        raise NotFoundError("Photo not found.")

    async def load_item_image(self, image_id: uuid.UUID) -> bytes:
        image = await self._session_get_image(image_id)
        if image is None:
            raise NotFoundError("Photo not found.")
        return await self._load_image(image.path)

    async def _session_get_image(self, image_id: uuid.UUID) -> StoreItemImage | None:
        return await self._items.session.get(StoreItemImage, image_id)

    async def _reloaded(self, item: StoreItem) -> StoreItem:
        """Re-read the item so the response carries the ids just assigned."""
        await self._items.session.flush()
        return await self._items.get_full(item.id) or item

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
        if store is None or not store.is_open_now or store.is_suspended:
            raise NotFoundError("Store not found.")
        return store

    async def list_available_items(self, store_id: uuid.UUID) -> list[StoreItem]:
        # Reachable only for an open store (the router resolves the store first).
        return await self._items.list_for_store(store_id, available_only=True)
