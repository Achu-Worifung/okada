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


class QuoteByCoordsRequest(BaseModel):
    pickup_lat: float = Field(ge=-90, le=90)
    pickup_lng: float = Field(ge=-180, le=180)
    dropoff_lat: float = Field(ge=-90, le=90)
    dropoff_lng: float = Field(ge=-180, le=180)


class EtaResponse(BaseModel):
    """A traffic-aware trip estimate: minutes to drive, and the road distance."""

    eta_min: int
    distance_km: float
