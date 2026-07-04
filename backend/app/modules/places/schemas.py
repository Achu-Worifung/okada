"""Pydantic schemas for the places module."""
from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field


class PlaceSuggestionRead(BaseModel):
    place_id: str
    title: str
    subtitle: str


class ResolvedPlaceRead(BaseModel):
    """A place suggestion resolved to coordinates + a formatted address."""

    address: str
    lat: float
    lng: float


class RoutePointRead(BaseModel):
    lat: float
    lng: float


class RouteRead(BaseModel):
    """The road polyline between two points, origin-first."""

    points: list[RoutePointRead]


class SavedPlaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    address: str
    area: str | None
    lat: float
    lng: float
    kind: str


class SavedPlaceCreate(BaseModel):
    label: str = Field(max_length=120)
    address: str = Field(max_length=255)
    area: str | None = Field(default=None, max_length=120)
    lat: float
    lng: float
    kind: str = Field(default="saved", max_length=20)
