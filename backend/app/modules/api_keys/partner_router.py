"""The programmatic Fleet API.

Thin routes authenticated by an API key (`Authorization: Bearer sk_live_…`). They
resolve the caller to its service-account user and delegate to the very same
services the rider app uses, so API-booked jobs behave — and are owner-scoped —
exactly like console-booked ones.

**The economics here are inverted from what this module used to do**, and that
inversion is the whole pivot. A "partner" was a *shipper*: it booked onto our
rider fleet and prepaid us through our own Paystack account, which made us the
courier in all but name. A partner is now a *fleet*: it brings its own riders,
its own licence and its own customers, and it settles with them directly. We
never see the fare, so there is nothing here to charge and no payment method to
register — see :func:`_resolve_billing`.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import GeoProviderDep, PaginationDep
from app.core.exceptions import AppError
from app.core.security import DbSession
from app.modules.api_keys.deps import (
    ApiKeyServiceDep,
    Partner,
    PartnerDep,
    get_api_partner,
)
from app.modules.api_keys.schemas import WebhookConfigRead, WebhookConfigUpdate
from app.modules.deliveries.router import DeliveryServiceDep, UserServiceDep
from app.modules.deliveries.schemas import DeliveryCreate, DeliveryRead
from app.modules.enums import PaymentMethod
from app.modules.pricing.router import PricingServiceDep
from app.modules.pricing.schemas import FareQuote, QuoteByCoordsRequest
from app.providers.maps.base import GeoPoint

router = APIRouter(
    prefix="/partner",
    tags=["partner"],
    dependencies=[Depends(get_api_partner)],
)


@router.post("/quotes", response_model=FareQuote)
async def quote(
    payload: QuoteByCoordsRequest,
    service: PricingServiceDep,
    geo: GeoProviderDep,
) -> FareQuote:
    """Fare for a pickup→dropoff pair, priced server-side (same rate card as the app).

    Returns a signed ``quote_token``; pass it back as ``quote_token`` on
    ``POST /partner/deliveries`` to be charged exactly this fare, so a store can
    quote its customer and have that number hold through booking even if the rate
    card moves in between.
    """
    distance = await geo.distance_km(
        GeoPoint(lat=payload.pickup_lat, lng=payload.pickup_lng, address=""),
        GeoPoint(lat=payload.dropoff_lat, lng=payload.dropoff_lng, address=""),
    )
    return service.issue_quote(distance)


@router.post(
    "/deliveries", response_model=DeliveryRead, status_code=status.HTTP_201_CREATED
)
async def create_delivery(
    payload: DeliveryCreate,
    partner: PartnerDep,
    service: DeliveryServiceDep,
    users: UserServiceDep,
    session: DbSession,
) -> DeliveryRead:
    """Book a delivery on the partner's account (priced + dispatched server-side)."""
    await _resolve_billing(payload, partner, session)
    sender = await users.get(partner.user_id)
    delivery = await service.create(sender, payload)
    return DeliveryRead.model_validate(delivery)


async def _resolve_billing(
    payload: DeliveryCreate, partner: Partner, session: AsyncSession
) -> None:
    """Settle how this job is paid for — which, from our side, is "not by us".

    The fleet's rider collects at the door and the fleet reconciles that against
    its own books, so every API booking is recorded as ``CASH``: a bookkeeping
    fact about money that moved between two other parties, not a transaction we
    are party to. This is the opposite of the rule that used to live here, which
    *refused* cash and demanded a prepaid Mobile Money account in our Paystack
    balance — the single most licence-triggering behaviour in the codebase.

    An explicit ``paystack`` is refused rather than quietly downgraded. A caller
    asking us to take a card is working from the old contract, and silently
    booking the job as cash would leave them believing a fare had been collected
    when none had. Fail loudly and say why.
    """
    if payload.payment_method is not PaymentMethod.CASH:
        raise AppError(
            "This API no longer collects fares. Your fleet's rider collects "
            "from your customer and you settle with them directly — book with "
            "payment_method 'cash', which records the amount for your records "
            "without any money passing through us."
        )
    # Nothing to resolve: no saved account, no charge, no custody.
    payload.payment_method_id = None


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
