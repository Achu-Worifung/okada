"""Pydantic schemas for stores and catalog items."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.enums import AttributeType, StoreCategory
from app.modules.stores.hours import as_utc, format_hhmm, parse_hhmm


def _clean_options(values: list[str]) -> list[str]:
    """Trim, drop blanks, and de-duplicate while keeping the seller's order.

    Order is theirs to choose — S/M/L is not alphabetical — so this cannot sort.
    """
    seen: set[str] = set()
    out: list[str] = []
    for raw in values:
        value = raw.strip()
        if value and value not in seen:
            seen.add(value)
            out.append(value)
    return out


# --- Attributes + groups ---------------------------------------------------


class AttributeWrite(BaseModel):
    """Create/replace one of a store's option sets."""

    name: str = Field(min_length=1, max_length=60)
    type: AttributeType = AttributeType.SELECT
    options: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("name")
    @classmethod
    def _trim_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Give the attribute a name.")
        return trimmed

    @field_validator("options")
    @classmethod
    def _tidy_options(cls, value: list[str]) -> list[str]:
        return _clean_options(value)


class AttributeUpdate(BaseModel):
    """A partial edit — only the supplied fields change."""

    name: str | None = Field(default=None, min_length=1, max_length=60)
    type: AttributeType | None = None
    options: list[str] | None = Field(default=None, max_length=100)

    @field_validator("name")
    @classmethod
    def _trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Give the attribute a name.")
        return trimmed

    @field_validator("options")
    @classmethod
    def _tidy_options(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else _clean_options(value)


class AttributeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    type: AttributeType
    options: list[str]
    created_at: datetime


class AttributeGroupWrite(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    attribute_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)

    @field_validator("name")
    @classmethod
    def _trim_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Give the group a name.")
        return trimmed


class AttributeGroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    attribute_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)


class AttributeGroupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    # Resolved, not just ids: the editor needs each attribute's options to tick
    # them, and a second round-trip per group to fetch them is wasted.
    attributes: list[AttributeRead] = []
    created_at: datetime


# --- Item images + variants ------------------------------------------------


class ItemImageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int


class ItemImageSetWrite(BaseModel):
    """A set the editor is asking to keep or create.

    ``id`` is what distinguishes the two: present means "this existing set,
    relabelled/reordered"; absent means a new one. Photos are *not* set here —
    they are binary uploads through ``POST /seller/items/{id}/images``, the same
    split the store logo and banner use.
    """

    id: uuid.UUID | None = None
    label: str = Field(default="", max_length=60)


class ItemImageSetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    position: int
    images: list[ItemImageRead] = []


class VariantWrite(BaseModel):
    """One combination the seller has priced.

    Matched to an existing row by ``sku`` on save, so re-saving an item the
    seller only re-priced keeps each variant's id (and the orders pointing at
    it) rather than deleting and recreating the row underneath them.
    """

    sku: str = Field(min_length=1, max_length=80)
    option_values: dict[str, str] = Field(default_factory=dict)
    price: float = Field(ge=0)
    stock: int | None = Field(default=None, ge=0)
    is_active: bool = True
    image_set_id: uuid.UUID | None = None

    @field_validator("sku")
    @classmethod
    def _trim_sku(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("A variant needs a SKU.")
        return trimmed


class VariantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_id: uuid.UUID
    sku: str
    option_values: dict[str, str]
    price: float
    stock: int | None
    is_active: bool
    position: int
    image_set_id: uuid.UUID | None
    label: str
    in_stock: bool
    # True for a flat item's stock counter — a row to count, not an option to
    # offer. A client that renders a chooser must skip it; ``has_options`` on
    # the item is the pre-answered version of that question.
    is_default: bool


class ItemAttributeSelection(BaseModel):
    """Which attribute an item varies by, and the values ticked for it."""

    attribute_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=60)
    type: AttributeType = AttributeType.SELECT
    selected: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("selected")
    @classmethod
    def _tidy_selected(cls, value: list[str]) -> list[str]:
        return _clean_options(value)


# --- Opening hours ---------------------------------------------------------


class OpeningHoursWrite(BaseModel):
    """One stretch of a weekday the store trades in, as the seller wrote it.

    Times are ``HH:MM`` on a 24-hour clock. A closing time at or before the
    opening one means the window runs past midnight (``"18:00"`` → ``"02:00"``
    is Friday evening into Saturday), and ``"24:00"`` is the end of the day.
    """

    weekday: int = Field(ge=0, le=6, description="0 = Monday, 6 = Sunday.")
    opens_at: str
    closes_at: str

    @field_validator("opens_at", "closes_at")
    @classmethod
    def _valid_time(cls, value: str) -> str:
        parse_hhmm(value)  # raises with a readable message when it isn't one
        return value.strip()

    @model_validator(mode="after")
    def _not_empty(self) -> OpeningHoursWrite:
        if parse_hhmm(self.opens_at) == parse_hhmm(self.closes_at):
            raise ValueError(
                "An opening that starts and ends at the same time is empty — "
                'use 00:00 to 24:00 for a day you never close.'
            )
        return self

    @property
    def minutes(self) -> tuple[int, int]:
        """``(opens_at, closes_at)`` as minutes since midnight."""
        return parse_hhmm(self.opens_at), parse_hhmm(self.closes_at)


class OpeningHoursRead(BaseModel):
    """A stored window, normalized: inside one day, no overlaps."""

    model_config = ConfigDict(from_attributes=True)

    weekday: int
    opens_at: str
    closes_at: str

    @model_validator(mode="before")
    @classmethod
    def _from_minutes(cls, data: object) -> object:
        """Render the ORM row's minutes-since-midnight back as ``HH:MM``."""
        opens = getattr(data, "opens_at", None)
        if isinstance(opens, int):
            return {
                "weekday": data.weekday,
                "opens_at": format_hhmm(opens),
                "closes_at": format_hhmm(data.closes_at),
            }
        return data


class StorePause(BaseModel):
    """Shut the store for a while without touching its hours.

    ``until`` empty means "until the next time the schedule opens me" — the
    common case (sold out for today), and the one where a seller would
    otherwise have to remember to reopen in the morning.
    """

    until: datetime | None = None

    @field_validator("until")
    @classmethod
    def _aware(cls, value: datetime | None) -> datetime | None:
        """A time sent without an offset is read as UTC, not rejected — the
        clock a seller means is the one on the wall."""
        return None if value is None else as_utc(value)


class StoreUpdate(BaseModel):
    """Seller edits to their store profile. All fields optional — only the ones
    supplied are changed (a partial update).

    The logo and banner images are *not* set here — they are binary uploads
    handled by the dedicated ``PUT /seller/store/logo`` / ``…/banner`` routes,
    so this stays a plain JSON patch of scalar fields.
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    category: StoreCategory | None = None
    address: str | None = Field(default=None, max_length=255)
    lat: float | None = None
    lng: float | None = None
    region_id: uuid.UUID | None = None
    is_open: bool | None = None
    hours_enabled: bool | None = None
    # Supplying this *replaces* the whole week, the way variants replace an
    # item's matrix: the editor always sends the full schedule it is showing,
    # and merging half a week into the other half is not something a seller
    # could predict. Omit it to leave the hours alone.
    hours: list[OpeningHoursWrite] | None = Field(default=None, max_length=70)


class StoreItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    # The item's own price. With variants it is the fallback/"from" price; every
    # variant carries the one actually charged.
    price: float = Field(ge=0)
    category: StoreCategory | None = None
    is_available: bool = True
    low_stock_at: int = Field(default=5, ge=0, le=10000)
    # How many of a *flat* item are on the shelf, or None to not count them —
    # the jollof seller leaves it out, the electronics seller fills it in. Only
    # for items with no variants: one that has them counts per combination, and
    # sending both is refused rather than silently resolved.
    stock: int | None = Field(default=None, ge=0)
    # Both optional: an item with neither is the flat item this API has always
    # taken, and the dashboard's "just a name and a price" path still posts
    # exactly that.
    attribute_selection: list[ItemAttributeSelection] = Field(
        default_factory=list, max_length=10
    )
    variants: list[VariantWrite] = Field(default_factory=list, max_length=200)


class StoreItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    price: float | None = Field(default=None, ge=0)
    category: StoreCategory | None = None
    is_available: bool | None = None
    low_stock_at: int | None = Field(default=None, ge=0, le=10000)
    # A flat item's shelf count. Unlike the fields above, an explicit null is
    # meaningful here — it means "stop counting" — so the service reads
    # ``model_fields_set`` rather than the value to tell that from "leave it".
    stock: int | None = Field(default=None, ge=0)
    # Supplying either one *replaces* the whole set — the editor always sends
    # the full matrix it is showing, and a partial merge of a cartesian product
    # is not something a seller could predict. Omit them to leave both alone,
    # which is what the quick inline edits (rename, hide, re-price) do.
    attribute_selection: list[ItemAttributeSelection] | None = Field(
        default=None, max_length=10
    )
    variants: list[VariantWrite] | None = Field(default=None, max_length=200)
    image_sets: list[ItemImageSetWrite] | None = Field(default=None, max_length=50)


class StoreItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    store_id: uuid.UUID
    name: str
    description: str | None
    price: float
    photo_path: str | None
    category: StoreCategory | None
    is_available: bool
    low_stock_at: int
    created_at: datetime

    attribute_selection: list[ItemAttributeSelection] = []
    variants: list[VariantRead] = []
    image_sets: list[ItemImageSetRead] = []
    # None when nothing is counted — see StoreItem.total_stock. For a flat item
    # that counts, this is the whole answer: its one stock variant's count.
    total_stock: int | None = None
    # Whether to make the customer choose before adding to a cart. Answered here
    # rather than left to each client to infer from the variant list, which a
    # flat item's stock counter would otherwise make look like an option.
    has_options: bool = False


class StoreRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    seller_id: uuid.UUID
    name: str
    description: str | None
    logo_path: str | None
    banner_path: str | None
    category: StoreCategory | None
    address: str | None
    lat: float | None
    lng: float | None
    region_id: uuid.UUID | None
    # The seller's master switch. Whether an order can be placed *right now* is
    # ``is_open_now``, which narrows this by the opening hours and any pause —
    # that is the one to show as "Open"/"Closed".
    is_open: bool
    is_open_now: bool
    is_deliverable: bool
    hours_enabled: bool
    hours: list[OpeningHoursRead] = []
    closed_until: datetime | None = None
    # When trading next starts/stops, so a client can say "Opens Monday 08:00"
    # or "Closing at 21:00" without re-deriving the schedule. Either is None
    # when it does not apply — see the properties they come from.
    opens_next: datetime | None = None
    closes_next: datetime | None = None
    rating_avg: float
    rating_count: int
    created_at: datetime


class StoreWithItemsRead(StoreRead):
    """A store plus its catalog — the customer store-detail payload."""

    items: list[StoreItemRead] = []
