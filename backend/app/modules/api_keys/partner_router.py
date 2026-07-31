"""The programmatic Partner API.

Thin routes authenticated by an API key (`Authorization: Bearer sk_live_…`). They
resolve the partner to its service-account user and delegate to the very same
services the mobile app uses, so partner deliveries behave — and are owner-scoped
— exactly like a sender's.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.core.deps import GeoProviderDep, PaginationDep
from app.modules.api_keys.deps import ApiKeyServiceDep, PartnerDep, get_api_partner
from app.modules.api_keys.schemas import WebhookConfigRead, WebhookConfigUpdate
from app.modules.deliveries.router import DeliveryServiceDep, UserServiceDep
from app.modules.deliveries.schemas import DeliveryCreate, DeliveryRead
from app.modules.pricing.router import PricingServiceDep
from app.modules.pricing.schemas import FareBreakdown, QuoteByCoordsRequest
from app.providers.maps.base import GeoPoint

router = APIRouter(
    prefix="/partner",
    tags=["partner"],
    dependencies=[Depends(get_api_partner)],
)


@router.post("/quotes", response_model=FareBreakdown)
async def quote(
    payload: QuoteByCoordsRequest,
    service: PricingServiceDep,
    geo: GeoProviderDep,
) -> FareBreakdown:
    """Fare for a pickup→dropoff pair, priced server-side (same rate card as the app)."""
    distance = await geo.distance_km(
        GeoPoint(lat=payload.pickup_lat, lng=payload.pickup_lng, address=""),
        GeoPoint(lat=payload.dropoff_lat, lng=payload.dropoff_lng, address=""),
    )
    return service.quote(distance)


@router.post(
    "/deliveries", response_model=DeliveryRead, status_code=status.HTTP_201_CREATED
)
async def create_delivery(
    payload: DeliveryCreate,
    partner: PartnerDep,
    service: DeliveryServiceDep,
    users: UserServiceDep,
) -> DeliveryRead:
    """Book a delivery on the partner's account (priced + dispatched server-side)."""
    sender = await users.get(partner.user_id)
    delivery = await service.create(sender, payload)
    return DeliveryRead.model_validate(delivery)


@router.get("/deliveries", response_model=list[DeliveryRead])
async def list_deliveries(
    partner: PartnerDep,
    service: DeliveryServiceDep,
    pagination: PaginationDep,
) -> list[DeliveryRead]:
    deliveries = await service.list_for_sender(
        partner.user_id, limit=pagination.limit, offset=pagination.offset
    )
    return [DeliveryRead.model_validate(d) for d in deliveries]


@router.get("/deliveries/{delivery_id}", response_model=DeliveryRead)
async def get_delivery(
    delivery_id: uuid.UUID, partner: PartnerDep, service: DeliveryServiceDep
) -> DeliveryRead:
    delivery = await service.get_for_sender(delivery_id, partner.user_id)
    return DeliveryRead.model_validate(delivery)


@router.post("/deliveries/{delivery_id}/cancel", response_model=DeliveryRead)
async def cancel_delivery(
    delivery_id: uuid.UUID, partner: PartnerDep, service: DeliveryServiceDep
) -> DeliveryRead:
    delivery = await service.cancel(delivery_id, partner.user_id)
    return DeliveryRead.model_validate(delivery)


@router.get("/webhook", response_model=WebhookConfigRead)
async def get_webhook(partner: PartnerDep) -> WebhookConfigRead:
    """The partner's current callback URL (the secret is never read back)."""
    return WebhookConfigRead(webhook_url=partner.api_key.webhook_url)


@router.put("/webhook", response_model=WebhookConfigRead)
async def set_webhook(
    payload: WebhookConfigUpdate,
    partner: PartnerDep,
    keys: ApiKeyServiceDep,
) -> WebhookConfigRead:
    """Point (or clear) the status-callback URL. Setting one returns a fresh
    signing secret — capture it, it is not shown again."""
    url = str(payload.webhook_url) if payload.webhook_url is not None else None
    secret = await keys.set_webhook(partner.api_key, url)
    return WebhookConfigRead(webhook_url=url, webhook_secret=secret)
