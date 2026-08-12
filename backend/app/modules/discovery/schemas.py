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
    price: float
    photo_path: str | None
    category: StoreCategory | None
