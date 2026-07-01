"""Pydantic schemas for pricing/quotes."""
from __future__ import annotations

from pydantic import BaseModel, Field


class FareBreakdown(BaseModel):
    """An itemised, immutable fare quote in GH₵."""

    base_fare: float
    distance_km: float
    distance_fee: float
    service_fee: float
    total_fare: float


class QuoteByDistanceRequest(BaseModel):
    distance_km: float = Field(gt=0, le=200)


class QuoteByPlacesRequest(BaseModel):
    pickup_place_id: str
    dropoff_place_id: str
