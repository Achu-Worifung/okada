"""Store + catalog ORM models.

A :class:`Store` belongs 1:1 to a :class:`~app.modules.sellers.models.SellerAccount`
and holds the pickup location an order's delivery is dispatched from. Its
:class:`StoreItem` rows are the catalog customers browse and order.

A catalog item is either *flat* — one name, one price, the shape this module
started with — or *attribute-driven*: the seller defines reusable
:class:`StoreAttribute` option sets ("Size", "Colour"), ticks the values an item
comes in, and the dashboard generates one :class:`StoreItemVariant` per
combination, each with its own SKU, price and stock. Flat items keep working
untouched: they simply have no variants, and everything that reads a price falls
back to the item's own.

Stock is counted on the variant and nowhere else, which left a flat item — a
fridge, a phone — with nowhere to put a number. So a flat item that opts into
counting gets a single *stock variant*: one row, no option values, holding the
count. It is not a choice and is never offered as one (see
:pyattr:`StoreItem.has_options`); it exists so that reserving, restocking and
the low-stock list keep the one code path they already have.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.modules.enums import AttributeType, StoreCategory

# Imported as a module, not as names: "what time is it?" has to be one function
# for the model property and the SQL browse filter alike, so that a test (or a
# future timezone) can move both at once.
from app.modules.stores import hours as opening_hours
from app.modules.stores.hours import Window


class Store(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stores"

    seller_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("seller_accounts.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # A small square avatar for the store; the banner is a wide cover image that
    # heads the store screen. Both are backend-agnostic storage keys (see
    # app.core.storage), served back through the store's image routes.
    logo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    banner_path: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # The marketplace taxonomy this store is filed under — powers browse filters
    # and same-category recommendations. Optional until the seller picks one.
    category: Mapped[StoreCategory | None] = mapped_column(
        str_enum(StoreCategory, "store_category"), index=True, nullable=True
    )

    # Pickup location an order's delivery starts from. Nullable until the seller
    # fills it in from the dashboard — a store cannot open (or take orders)
    # without it, so :pyattr:`is_deliverable` gates that.
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    # The service area this store sits in, so customer browse can be scoped by
    # region the way rider onboarding is. Optional.
    region_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), index=True, nullable=True
    )

    # The master switch: a seller flips this once to start trading and again to
    # stop for good (a holiday, closing down). Only meaningful once the store is
    # deliverable (has a pickup location). Whether customers can order *right
    # now* is :pyattr:`is_open_now`, which narrows this by the opening hours.
    is_open: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Whether the weekly opening hours below decide when the store trades. Off
    # by default, so a store that has never set hours behaves exactly as it did
    # before they existed: open whenever ``is_open`` says so.
    hours_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # A temporary shut-down that expires by itself — "sold out, back tomorrow".
    # The point of an expiring pause is that the seller cannot forget to undo
    # it: at this instant the schedule takes over again.
    closed_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Operator moderation: a suspended store stops appearing to customers and
    # stops taking orders, regardless of is_open.
    is_suspended: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Denormalized review aggregates, recomputed when a review is published, so
    # browse/sort/recommendation reads never aggregate reviews live.
    rating_avg: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    rating_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    items: Mapped[list[StoreItem]] = relationship(
        back_populates="store",
        cascade="all, delete-orphan",
        order_by="StoreItem.created_at",
    )
    attributes: Mapped[list[StoreAttribute]] = relationship(
        back_populates="store",
        cascade="all, delete-orphan",
        order_by="StoreAttribute.name",
    )
    attribute_groups: Mapped[list[StoreAttributeGroup]] = relationship(
        back_populates="store",
        cascade="all, delete-orphan",
        order_by="StoreAttributeGroup.name",
    )
    # Eager, for the same reason as StoreItem.variants: every serialization of a
    # store now answers "open right now?", and that question reads the hours.
    hours: Mapped[list[StoreOpeningHours]] = relationship(
        back_populates="store",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="StoreOpeningHours.weekday, StoreOpeningHours.opens_at",
    )

    @property
    def is_deliverable(self) -> bool:
        """Whether the store has a pickup location an order can be dispatched from."""
        return self.address is not None and self.lat is not None and self.lng is not None

    @property
    def schedule(self) -> list[Window]:
        """The weekly opening hours as plain time windows."""
        return [Window(row.weekday, row.opens_at, row.closes_at) for row in self.hours]

    def is_open_at(self, moment: datetime) -> bool:
        """Whether customers could order at ``moment``, hours and pause included.

        Suspension is *not* checked here — that is an operator decision the
        callers already guard separately, and mixing the two would let a
        moderation state look like a scheduling one.
        """
        if not self.is_open:
            return False
        if self.closed_until is not None:
            if moment < opening_hours.as_utc(self.closed_until):
                return False
        if not self.hours_enabled:
            return True
        return opening_hours.covers(self.schedule, moment)

    @property
    def is_open_now(self) -> bool:
        """Whether customers can order right now. What every "Open"/"Closed"
        badge means, and what browse filters on."""
        return self.is_open_at(opening_hours.local_now())

    @property
    def opens_next(self) -> datetime | None:
        """When the store next takes orders, or ``None`` if that is now (or
        unknowable: no schedule to read it from)."""
        if self.is_open_now or not self.is_open:
            return None
        now = opening_hours.local_now()
        resumes = (
            opening_hours.as_utc(self.closed_until)
            if self.closed_until is not None
            else None
        )
        if resumes is not None and now < resumes:
            # Paused. It comes back at the pause's end, or at the first opening
            # after it if the schedule has it shut then.
            if not self.hours_enabled:
                return resumes
            if opening_hours.covers(self.schedule, resumes):
                return resumes
            return opening_hours.next_open_at(self.schedule, resumes)
        if not self.hours_enabled:
            return None
        return opening_hours.next_open_at(self.schedule, now)

    @property
    def closes_next(self) -> datetime | None:
        """When the store stops taking orders, or ``None`` while it is shut (or
        trading with no schedule to close it)."""
        if not self.is_open_now or not self.hours_enabled:
            return None
        return opening_hours.next_close_at(self.schedule, opening_hours.local_now())


class StoreOpeningHours(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One stretch of one weekday a store trades in.

    A day can have several — lunch and dinner service is two rows, not one long
    one — and a night that runs past midnight is stored as two rows either side
    of it, so a lookup never has to reason about wrapping. See
    :mod:`app.modules.stores.hours`, which owns that normalization.
    """

    __tablename__ = "store_hours"
    # Browse asks "open at this minute today?" of every store it lists, which
    # is a lookup by (store, weekday).
    __table_args__ = (Index("ix_store_hours_store_weekday", "store_id", "weekday"),)

    store_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    #: 0 = Monday, matching ``datetime.weekday()``.
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    #: Minutes since midnight. ``closes_at`` may be 1440 (midnight, day's end).
    opens_at: Mapped[int] = mapped_column(Integer, nullable=False)
    closes_at: Mapped[int] = mapped_column(Integer, nullable=False)

    store: Mapped[Store] = relationship(back_populates="hours")


class StoreItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One catalog entry a customer can add to a cart and order."""

    __tablename__ = "store_items"

    store_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), index=True, nullable=False
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Price in GH₵. Float to match the rest of the money in this codebase.
    price: Mapped[float] = mapped_column(Float, nullable=False)
    photo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # An optional per-item category, defaulting to the store's when unset, so the
    # cross-store item feed and search can filter by category too.
    category: Mapped[StoreCategory | None] = mapped_column(
        str_enum(StoreCategory, "store_category"), index=True, nullable=True
    )
    # A seller can hide an item without deleting it (out of stock today).
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Which attributes this item comes in, and which of each attribute's values
    # were ticked — the input the variant matrix was generated from:
    #
    #   [{"attribute_id": "…", "name": "Size", "type": "select",
    #     "selected": ["S", "M"]}, …]
    #
    # Denormalised on purpose. It is a *snapshot of the seller's choices*, not a
    # foreign key: renaming or deleting the "Size" attribute later must not
    # silently rewrite (or orphan) the variants already generated from it, and
    # the editor needs the name it was saved under to line up with each
    # variant's ``option_values``. Reassign the whole list to change it — plain
    # JSON columns do not flush in-place mutation.
    attribute_selection: Mapped[list[dict]] = mapped_column(
        JSON, default=list, nullable=False
    )

    # At or below this many in stock, a variant is called out on the dashboard's
    # low-stock list. Per item because "getting low" means something different
    # for jollof than for a fridge.
    low_stock_at: Mapped[int] = mapped_column(Integer, default=5, nullable=False)

    store: Mapped[Store] = relationship(back_populates="items")
    # Eager by default, like Order.delivery. An item is serialized from a dozen
    # places — the seller catalog, customer browse, search, the item feed, order
    # pricing — and every one of them reads these. Leaving it to each call site
    # to remember the loader option means the one that forgets doesn't return
    # less data, it raises MissingGreenlet mid-serialization.
    variants: Mapped[list[StoreItemVariant]] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="StoreItemVariant.position",
    )
    image_sets: Mapped[list[StoreItemImageSet]] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="StoreItemImageSet.position",
    )

    @property
    def total_stock(self) -> int | None:
        """Stock across every variant, or ``None`` when nothing is tracked.

        ``None`` and ``0`` are opposite answers — "we don't count this" versus
        "there are none left" — so an untracked item must never report zero.
        """
        tracked = [v.stock for v in self.variants if v.stock is not None]
        return sum(tracked) if tracked else None

    @property
    def sellable_variants(self) -> list[StoreItemVariant]:
        """The combinations a customer is offered. A variant the seller switched
        off is not one of them."""
        return [v for v in self.variants if v.is_active]

    @property
    def stock_variant(self) -> StoreItemVariant | None:
        """The row a flat item's stock is counted on, if it counts any.

        There is at most one, and an item that has it has nothing else: a stock
        variant and a real combination are mutually exclusive, which the write
        path enforces.
        """
        return next((v for v in self.variants if v.is_default), None)

    @property
    def has_options(self) -> bool:
        """Whether a customer has a choice to make before ordering this.

        Not the same as "has variants": a stock variant is a counter, not a
        choice, and asking someone to pick their one and only option is the
        kind of dialog that makes an app feel broken.
        """
        return any(not v.is_default for v in self.sellable_variants)

    @property
    def display_price(self) -> float:
        """What to quote for this item.

        For an item with variants, ``price`` is only the fallback the seller
        typed before pricing the matrix — nobody pays it, and a Family portion
        may cost three times as much. The number worth showing is the cheapest
        thing actually on offer, which is what "from GH₵ 35" means.
        """
        sellable = self.sellable_variants
        return min((v.price for v in sellable), default=self.price)

    @property
    def price_varies(self) -> bool:
        """Whether the options genuinely cost different amounts.

        A shirt priced the same in every colour has *a* price, and hedging it
        with "from" would make the listing read as evasive for no reason.
        """
        prices = {v.price for v in self.sellable_variants}
        return len(prices) > 1


class StoreAttribute(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A reusable option set a store's items can vary by — "Size", "Colour".

    Scoped to one store rather than the marketplace: a pharmacy's "Strength" and
    a boutique's "Size" have nothing to say to each other, and a seller editing
    their own list must never move another shop's ground.
    """

    __tablename__ = "store_attributes"
    __table_args__ = (UniqueConstraint("store_id", "name", name="uq_store_attr_name"),)

    store_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    type: Mapped[AttributeType] = mapped_column(
        str_enum(AttributeType, "attribute_type"),
        default=AttributeType.SELECT,
        nullable=False,
    )
    # The values on offer, e.g. ["S", "M", "L"]. Reassign to change (see
    # StoreItem.attribute_selection).
    options: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    store: Mapped[Store] = relationship(back_populates="attributes")
    groups: Mapped[list[StoreAttributeGroup]] = relationship(
        secondary="store_attribute_group_members",
        back_populates="attributes",
        order_by="StoreAttributeGroup.name",
    )


class StoreAttributeGroup(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A named bundle of attributes — "Apparel" = Size + Colour.

    Purely a convenience for the item editor: picking a group ticks its
    attributes in one go instead of six. Nothing downstream reads groups, which
    is why deleting one never touches an item.
    """

    __tablename__ = "store_attribute_groups"
    __table_args__ = (
        UniqueConstraint("store_id", "name", name="uq_store_attr_group_name"),
    )

    store_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)

    store: Mapped[Store] = relationship(back_populates="attribute_groups")
    attributes: Mapped[list[StoreAttribute]] = relationship(
        secondary="store_attribute_group_members",
        back_populates="groups",
        order_by="StoreAttribute.name",
    )


class StoreAttributeGroupMember(Base):
    """Which attributes belong to which group (many-to-many)."""

    __tablename__ = "store_attribute_group_members"

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("store_attribute_groups.id", ondelete="CASCADE"),
        primary_key=True,
    )
    attribute_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("store_attributes.id", ondelete="CASCADE"),
        primary_key=True,
    )


class StoreItemImageSet(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A group of photos shared by every variant it covers.

    Photographing a shirt once per colour and reusing that set across its four
    sizes is the whole point: without sets, a 3-colour × 4-size item asks the
    seller for twelve uploads of the same three shirts.
    """

    __tablename__ = "store_item_image_sets"

    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("store_items.id", ondelete="CASCADE"), index=True, nullable=False
    )
    label: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    item: Mapped[StoreItem] = relationship(back_populates="image_sets")
    images: Mapped[list[StoreItemImage]] = relationship(
        back_populates="image_set",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="StoreItemImage.position",
    )


class StoreItemImage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One photo in a set — a storage key, served back by the image routes."""

    __tablename__ = "store_item_images"

    set_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("store_item_image_sets.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    path: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    image_set: Mapped[StoreItemImageSet] = relationship(back_populates="images")


class StoreItemVariant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One buyable combination of an item's attribute values.

    "Jollof · Large", "Tee · black · M". Generated from the item's
    :pyattr:`~StoreItem.attribute_selection` as the cartesian product of the
    ticked values, then priced and stocked individually — which is why price and
    stock live here and not on the item.
    """

    __tablename__ = "store_item_variants"
    __table_args__ = (UniqueConstraint("item_id", "sku", name="uq_item_variant_sku"),)

    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("store_items.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # Human-readable and derived from the values (SIZ-M-COL-BLACK), so a seller
    # reading a packing list recognises the row without a lookup.
    sku: Mapped[str] = mapped_column(String(80), nullable=False)
    # {"Size": "M", "Colour": "black"} — keyed by attribute *name*, matching the
    # snapshot in StoreItem.attribute_selection.
    option_values: Mapped[dict[str, str]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    price: Mapped[float] = mapped_column(Float, nullable=False)
    # None = not counted. Distinct from 0 (sold out) — see StoreItem.total_stock.
    stock: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # A flat item's stock counter rather than a combination anyone chooses (see
    # this module's docstring). A column and not "option_values == {}" because
    # every query that has to tell the two apart — the catalog's option count,
    # the customer payload — would otherwise be introspecting JSON in SQL.
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # A seller can retire one combination (the black M) without touching the
    # rest, the way is_available hides a whole item.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # SET NULL rather than CASCADE: deleting a set of photos must not delete the
    # thing being sold.
    image_set_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("store_item_image_sets.id", ondelete="SET NULL"), nullable=True
    )

    item: Mapped[StoreItem] = relationship(back_populates="variants")
    image_set: Mapped[StoreItemImageSet | None] = relationship()

    @property
    def label(self) -> str:
        """"black · M" — the variant named the way the seller ticked it."""
        return " · ".join(str(v) for v in self.option_values.values() if v)

    @property
    def in_stock(self) -> bool:
        """Whether it can be ordered right now. Untracked stock is always yes."""
        return self.is_active and (self.stock is None or self.stock > 0)
