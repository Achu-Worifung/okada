"""The programmatic Partner API.

Thin routes authenticated by an API key (`Authorization: Bearer sk_live_…`). They
resolve the partner to its service-account user and delegate to the very same
services the mobile app uses, so partner deliveries behave — and are owner-scoped
— exactly like a sender's.

The one place partner behaviour deliberately parts from the app's is billing:
see :func:`_resolve_billing`. Deliveries are prepaid and there is no human on
this side of the request to finish a hosted checkout, so a booking must resolve
to an account registered under ``/partner/payment-methods``.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import GeoProviderDep, PaginationDep, PaystackProviderDep
from app.core.exceptions import AppError, NotFoundError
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
from app.modules.payment_methods.repository import SavedPaymentMethodRepository
from app.modules.payment_methods.schemas import PaymentMethodCreate, PaymentMethodRead
from app.modules.payment_methods.service import add_for_user, default_for_user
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
    """Point a booking at the Mobile Money account the partner registered.

    Two rules, both following from deliveries being prepaid.

    ``cash`` is refused. Riders carry no money and collect nothing at the door,
    so a cash booking is a delivery that would be ridden and never paid for —
    ``PaymentMethod.CASH`` survives in the enum for rows written before that was
    settled, not as something bookable.

    A Mobile Money booking must resolve to a saved account. In the app it need
    not: a sender naming none gets a Paystack hosted checkout and finishes it on
    their phone. A partner has nobody to send to a checkout page — this is a
    server talking to a server — so the transaction would sit unpaid behind a
    delivery already out with a rider. It resolves either explicitly or by
    falling back to the account default, and is refused when there is neither.
    """
    if payload.payment_method is PaymentMethod.CASH:
        raise AppError(
            "Deliveries are prepaid — riders do not collect cash. Book with "
            "payment_method 'paystack' against a registered Mobile Money "
            "account."
        )
    if payload.payment_method_id is not None:
        # Left as given — DeliveryService checks it belongs to this account and
        # 404s if it names a stranger's.
        return
    default = await default_for_user(
        SavedPaymentMethodRepository(session), partner.user_id
    )
    if default is None:
        raise AppError(
            "No Mobile Money account is registered on this partner account. "
            "Add one with POST /partner/payment-methods, or name one with "
            "payment_method_id."
        )
    payload.payment_method_id = default.id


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


@router.get("/payment-methods", response_model=list[PaymentMethodRead])
async def list_payment_methods(
    partner: PartnerDep, session: DbSession
) -> list[PaymentMethodRead]:
    """The Mobile Money accounts this partner can be debited from, default first."""
    methods = await SavedPaymentMethodRepository(session).list_for_user(
        partner.user_id
    )
    return [PaymentMethodRead.model_validate(method) for method in methods]


@router.post(
    "/payment-methods",
    response_model=PaymentMethodRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_payment_method(
    payload: PaymentMethodCreate,
    partner: PartnerDep,
    session: DbSession,
    paystack: PaystackProviderDep,
) -> PaymentMethodRead:
    """Register a Mobile Money account to pay for this account's deliveries."""
    method = await add_for_user(
        SavedPaymentMethodRepository(session),
        partner.user_id,
        payload,
        paystack=paystack,
    )
    return PaymentMethodRead.model_validate(method)


@router.delete("/payment-methods/{method_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_payment_method(
    method_id: uuid.UUID, partner: PartnerDep, session: DbSession
) -> None:
    """Remove an account. Deliveries already booked against it are unaffected."""
    repository = SavedPaymentMethodRepository(session)
    method = await repository.get_for_user(method_id, partner.user_id)
    if method is None:
        raise NotFoundError("Payment method not found.")
    await repository.delete(method)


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
