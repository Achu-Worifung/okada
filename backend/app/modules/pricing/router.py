"""HTTP routes for pricing quotes."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.deps import GeoProviderDep
from app.modules.pricing.schemas import (
    EtaResponse,
    FareBreakdown,
    QuoteByCoordsRequest,
    QuoteByDistanceRequest,
    QuoteByPlacesRequest,
)
from app.modules.pricing.service import PricingService
from app.providers.maps.base import GeoPoint

router = APIRouter(prefix="/pricing", tags=["pricing"])


def get_pricing_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> PricingService:
    return PricingService(settings)


PricingServiceDep = Annotated[PricingService, Depends(get_pricing_service)]


@router.post("/quote", response_model=FareBreakdown)
async def quote_by_distance(
    payload: QuoteByDistanceRequest, service: PricingServiceDep
) -> FareBreakdown:
    return service.quote(payload.distance_km)


@router.post("/quote/places", response_model=FareBreakdown)
async def quote_by_places(
    payload: QuoteByPlacesRequest,
    service: PricingServiceDep,
    geo: GeoProviderDep,
) -> FareBreakdown:
    pickup = await geo.resolve(payload.pickup_place_id)
    dropoff = await geo.resolve(payload.dropoff_place_id)
    distance = await geo.distance_km(pickup, dropoff)
    return service.quote(distance)


@router.post("/quote/coords", response_model=FareBreakdown)
async def quote_by_coords(
    payload: QuoteByCoordsRequest,
    service: PricingServiceDep,
    geo: GeoProviderDep,
) -> FareBreakdown:
    """Quote from raw coordinates — supports 'use current location' pickups that
    have no place_id."""
    distance = await geo.distance_km(
        GeoPoint(lat=payload.pickup_lat, lng=payload.pickup_lng, address=""),
        GeoPoint(lat=payload.dropoff_lat, lng=payload.dropoff_lng, address=""),
    )
    return service.quote(distance)


@router.post("/eta", response_model=EtaResponse)
async def eta_by_coords(
    payload: QuoteByCoordsRequest,
    geo: GeoProviderDep,
) -> EtaResponse:
    """Traffic-aware trip estimate for a pickup→dropoff pair (drive time + km)."""
    origin = GeoPoint(lat=payload.pickup_lat, lng=payload.pickup_lng, address="")
    dest = GeoPoint(lat=payload.dropoff_lat, lng=payload.dropoff_lng, address="")
    minutes = await geo.travel_time_minutes(origin, dest)
    distance = await geo.distance_km(origin, dest)
    return EtaResponse(eta_min=max(1, round(minutes)), distance_km=round(distance, 2))
