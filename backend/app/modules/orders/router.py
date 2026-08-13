"""HTTP routes for marketplace orders.

Two routers:

* ``router`` (``/orders`` prefix, mobile user session) — a customer quotes,
  places, lists, tracks and cancels their own orders.
* ``seller_router`` (``/seller`` prefix, seller session) — a seller works their
  store's incoming order queue.
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.config import Settings, get_settings
from app.core.deps import GeoProviderDep, PaginationDep, PaystackProviderDep
from app.core.security import CurrentUserId, DbSession
from app.modules.deliveries.router import DeliveryServiceDep
from app.modules.enums import OrderStatus
from app.modules.notifications.factory import build_notifier
from app.modules.orders.repository import OrderRepository
from app.modules.orders.schemas import (
    OrderCreate,
    OrderQuoteRequest,
    OrderQuoteResponse,
    OrderRead,
)
from app.modules.orders.service import OrderService
from app.modules.payment_methods.repository import SavedPaymentMethodRepository
from app.modules.payments.repository import PaymentRepository
from app.modules.payments.service import PaymentService
from app.modules.platform.runtime import RuntimeSettingsDep
from app.modules.pricing.service import PricingService
from app.modules.sellers.deps import CurrentSeller, StoreServiceDep
from app.modules.sellers.notify import SellerNotifier
from app.modules.sellers.repository import SellerAccountRepository
from app.modules.stores.repository import StoreItemRepository, StoreRepository
from app.modules.users.repository import UserRepository
from app.providers.email.factory import build_email_sender
from app.providers.sms.factory import build_sms_sender


def get_order_service(
    session: DbSession,
    geo: GeoProviderDep,
    paystack: PaystackProviderDep,
    settings: RuntimeSettingsDep,
    deliveries: DeliveryServiceDep,
    base_settings: Annotated[Settings, Depends(get_settings)],
) -> OrderService:
    return OrderService(
        orders=OrderRepository(session),
        stores=StoreRepository(session),
        items=StoreItemRepository(session),
        users=UserRepository(session),
        payment_methods=SavedPaymentMethodRepository(session),
        pricing=PricingService(settings),
        payments=PaymentService(
            repository=PaymentRepository(session), paystack=paystack
        ),
        deliveries=deliveries,
        geo=geo,
        accounts=SellerAccountRepository(session),
        seller_notifier=SellerNotifier(
            email=build_email_sender(base_settings),
            sms=build_sms_sender(base_settings),
        ),
        notifier=build_notifier(session, base_settings),
    )


OrderServiceDep = Annotated[OrderService, Depends(get_order_service)]

# --- Customer-facing ------------------------------------------------------

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("/quote", response_model=OrderQuoteResponse)
async def quote_order(
    payload: OrderQuoteRequest, user_id: CurrentUserId, service: OrderServiceDep
) -> OrderQuoteResponse:
    """Item subtotal + delivery fare + total, before committing to the order."""
    return await service.quote(user_id, payload)


@router.post("", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
async def place_order(
    payload: OrderCreate, user_id: CurrentUserId, service: OrderServiceDep
) -> OrderRead:
    order = await service.place(user_id, payload)
    return service.to_read(order)


@router.get("", response_model=list[OrderRead])
async def list_orders(
    user_id: CurrentUserId, service: OrderServiceDep, pagination: PaginationDep
) -> list[OrderRead]:
    orders = await service.list_for_customer(
        user_id, limit=pagination.limit, offset=pagination.offset
    )
    return [service.to_read(o) for o in orders]


@router.get("/{order_id}", response_model=OrderRead)
async def get_order(
    order_id: uuid.UUID, user_id: CurrentUserId, service: OrderServiceDep
) -> OrderRead:
    order = await service.get_for_customer(user_id, order_id)
    return service.to_read(order)


@router.post("/{order_id}/cancel", response_model=OrderRead)
async def cancel_order(
    order_id: uuid.UUID, user_id: CurrentUserId, service: OrderServiceDep
) -> OrderRead:
    order = await service.cancel_for_customer(user_id, order_id)
    return service.to_read(order)


# --- Seller-facing (order queue) ------------------------------------------

seller_router = APIRouter(prefix="/seller", tags=["seller"])


@seller_router.get("/orders", response_model=list[OrderRead])
async def list_store_orders(
    account: CurrentSeller,
    service: OrderServiceDep,
    stores: StoreServiceDep,
    pagination: PaginationDep,
    order_status: OrderStatus | None = None,
) -> list[OrderRead]:
    store = await stores.get_for_seller(account.id)
    orders = await service.list_for_store(
        store.id,
        status=order_status,
        limit=pagination.limit,
        offset=pagination.offset,
    )
    return [service.to_read(o) for o in orders]


@seller_router.get("/orders/{order_id}", response_model=OrderRead)
async def get_store_order(
    order_id: uuid.UUID,
    account: CurrentSeller,
    service: OrderServiceDep,
    stores: StoreServiceDep,
) -> OrderRead:
    store = await stores.get_for_seller(account.id)
    order = await service.get_for_store(store.id, order_id)
    return service.to_read(order)


async def _advance(
    order_id: uuid.UUID,
    target: OrderStatus,
    account: CurrentSeller,
    service: OrderServiceDep,
    stores: StoreServiceDep,
) -> OrderRead:
    store = await stores.get_for_seller(account.id)
    order = await service.advance_by_seller(store.id, order_id, target)
    return service.to_read(order)


@seller_router.post("/orders/{order_id}/accept", response_model=OrderRead)
async def accept_order(
    order_id: uuid.UUID,
    account: CurrentSeller,
    service: OrderServiceDep,
    stores: StoreServiceDep,
) -> OrderRead:
    return await _advance(order_id, OrderStatus.ACCEPTED, account, service, stores)


@seller_router.post("/orders/{order_id}/prepare", response_model=OrderRead)
async def prepare_order(
    order_id: uuid.UUID,
    account: CurrentSeller,
    service: OrderServiceDep,
    stores: StoreServiceDep,
) -> OrderRead:
    return await _advance(order_id, OrderStatus.PREPARING, account, service, stores)


@seller_router.post("/orders/{order_id}/ready", response_model=OrderRead)
async def ready_order(
    order_id: uuid.UUID,
    account: CurrentSeller,
    service: OrderServiceDep,
    stores: StoreServiceDep,
) -> OrderRead:
    """Mark the order ready — spawns the store→customer delivery and dispatches a rider."""
    return await _advance(order_id, OrderStatus.READY, account, service, stores)


@seller_router.post("/orders/{order_id}/cancel", response_model=OrderRead)
async def seller_cancel_order(
    order_id: uuid.UUID,
    account: CurrentSeller,
    service: OrderServiceDep,
    stores: StoreServiceDep,
) -> OrderRead:
    return await _advance(order_id, OrderStatus.CANCELLED, account, service, stores)
