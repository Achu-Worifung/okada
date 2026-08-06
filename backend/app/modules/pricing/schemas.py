"""Pydantic schemas for pricing/quotes."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class FareBreakdown(BaseModel):
    """An itemised, immutable fare quote in GH₵."""

    base_fare: float
    distance_km: float
    distance_fee: float
    service_fee: float
    total_fare: float


class FareQuote(FareBreakdown):
    """A fare plus the lock that guarantees it at booking time.

    Extends :class:`FareBreakdown` (all the same fare fields), so existing
    clients that only read the amounts are unaffected. New clients keep
    ``quote_token`` and pass it back in ``DeliveryCreate.quote_token`` to be
    charged exactly this price — the ``quote_token`` is opaque and self-contained
    (a signed copy of the fare), honoured until ``expires_at``.
    """

    quote_id: str
    quote_token: str
    expires_at: datetime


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
