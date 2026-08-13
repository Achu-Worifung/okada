"""Schemas for discovery (cross-store search + feed)."""
from __future__ import annotations

import uuid

from pydantic import BaseModel

from app.modules.enums import StoreCategory


class ItemSearchResult(BaseModel):
    """A catalog item as it appears in a cross-store list — it carries its
    store's identity so the client can show which shop it's from and link to it."""

    id: uuid.UUID
    store_id: uuid.UUID
    store_name: str
    name: str
    description: str | None
    # The cheapest thing on offer, not the item's own fallback price — see
    # StoreItem.display_price. With price_varies set, the client says "from".
    price: float
    price_varies: bool = False
    photo_path: str | None
    category: StoreCategory | None


class RecommendedStore(BaseModel):
    """A store in a recommendation rail — enough to render a card + link."""

    id: uuid.UUID
    name: str
    category: StoreCategory | None
    rating_avg: float
    rating_count: int


class RecommendationsRead(BaseModel):
    """Heuristic home-screen rails: popular items, top-rated + nearby stores."""

    popular_items: list[ItemSearchResult]
    top_rated_stores: list[RecommendedStore]
    near_you: list[RecommendedStore]
