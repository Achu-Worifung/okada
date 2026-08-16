"""Order orchestration — checkout pricing, payment, seller lifecycle and the
bridge that turns a ready order into a dispatched delivery.

The delivery machinery (pricing, dispatch, tracking, payments) already exists;
this service composes it rather than re-implementing it. When a seller marks an
order ready, :meth:`_spawn_delivery` books a delivery from the store to the
customer through :class:`~app.modules.deliveries.service.DeliveryService`, so the
customer tracks the order with the same live tracking a package gets.
"""
from __future__ import annotations

import uuid

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from app.core.logging import get_logger
from app.modules.deliveries.schemas import DeliveryCreate
from app.modules.deliveries.service import DeliveryService
from app.modules.enums import (
    ORDER_CANCELLABLE_STATUSES,
    ORDER_TRANSITIONS,
    DeliveryStatus,
    OrderStatus,
    PackageSize,
    PaymentMethod,
    PaymentStatus,
    VerificationMethod,
)
from app.modules.notifications.base import Notifier, NullNotifier
from app.modules.orders.models import Order, OrderEvent, OrderItem
from app.modules.orders.repository import OrderRepository
from app.modules.orders.schemas import (
    OrderCreate,
    OrderQuoteRequest,
    OrderQuoteResponse,
    OrderRead,
)
from app.modules.payment_methods.models import SavedPaymentMethod
from app.modules.payment_methods.repository import SavedPaymentMethodRepository
from app.modules.payments.service import PaymentService
from app.modules.pricing.service import PricingService
from app.modules.sellers.notify import SellerNotifier
from app.modules.sellers.repository import SellerAccountRepository
from app.modules.stores.models import Store, StoreItem, StoreItemVariant
from app.modules.stores.repository import StoreItemRepository, StoreRepository
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.providers.maps.base import GeoPoint, GeoProvider

logger = get_logger(__name__)

# Statuses of the spawned delivery that map onto the order's tail lifecycle.
_DELIVERY_ACTIVE = frozenset(
    {DeliveryStatus.ACCEPTED, DeliveryStatus.PICKED_UP, DeliveryStatus.IN_TRANSIT}
)

# Customer-facing copy for the seller-driven order transitions worth a push. The
# rider-driven tail (out for delivery / delivered) is notified by the delivery.
_ORDER_STATUS_COPY: dict[OrderStatus, tuple[str, str]] = {
    OrderStatus.ACCEPTED: ("Order accepted", "The store is getting your order ready."),
    OrderStatus.PREPARING: ("Being prepared", "The store is preparing your order."),
    OrderStatus.READY: ("Finding a rider", "Your order is ready — we're finding a rider."),
    OrderStatus.CANCELLED: ("Order cancelled", "Your order was cancelled."),
}


def _payer_email(user: User) -> str:
    """Paystack needs a customer email; accounts are phone-only, so derive one
    (same scheme the delivery flow uses)."""
    digits = "".join(ch for ch in user.phone if ch.isdigit())
    return f"{digits or user.id.hex}@okadadrop.com"


class OrderService:
    def __init__(
        self,
        *,
        orders: OrderRepository,
        stores: StoreRepository,
        items: StoreItemRepository,
        users: UserRepository,
        payment_methods: SavedPaymentMethodRepository,
        pricing: PricingService,
        payments: PaymentService,
        deliveries: DeliveryService,
        geo: GeoProvider,
        accounts: SellerAccountRepository | None = None,
        seller_notifier: SellerNotifier | None = None,
        notifier: Notifier | None = None,
    ) -> None:
        self._orders = orders
        self._stores = stores
        self._items = items
        self._users = users
        self._payment_methods = payment_methods
        self._pricing = pricing
        self._payments = payments
        self._deliveries = deliveries
        self._geo = geo
        self._accounts = accounts
        self._seller_notifier = seller_notifier
        self._notifier = notifier or NullNotifier()

    # -- customer: quote + place -----------------------------------------

    async def quote(
        self, customer_id: uuid.UUID, req: OrderQuoteRequest
    ) -> OrderQuoteResponse:
        store = await self._open_store(req.store_id)
        subtotal, _, _ = await self._price_lines(store, req.items)
        distance_km, delivery_fare = await self._delivery_fare(
            store, req.dropoff_lat, req.dropoff_lng
        )
        return OrderQuoteResponse(
            item_subtotal=round(subtotal, 2),
            delivery_fare=delivery_fare,
            total=round(subtotal + delivery_fare, 2),
            distance_km=round(distance_km, 2),
        )

    async def place(self, customer_id: uuid.UUID, payload: OrderCreate) -> Order:
        customer = await self._users.get(customer_id)
        if customer is None:
            raise NotFoundError("Account not found.")
        if customer.is_banned:
            raise ForbiddenError("Your account is suspended.")

        store = await self._open_store(payload.store_id)
        subtotal, lines, reserved = await self._price_lines(store, payload.items)
        _, delivery_fare = await self._delivery_fare(
            store, payload.dropoff_lat, payload.dropoff_lng
        )
        total = round(subtotal + delivery_fare, 2)
        momo = await self._resolve_momo(customer_id, payload.payment_method_id)

        order = Order(
            customer_id=customer_id,
            store_id=store.id,
            store_name=store.name,
            status=OrderStatus.PLACED,
            item_subtotal=round(subtotal, 2),
            delivery_fare=delivery_fare,
            total=total,
            payment_method=payload.payment_method,
            payment_status=PaymentStatus.PENDING,
            dropoff_address=payload.dropoff_address,
            dropoff_lat=payload.dropoff_lat,
            dropoff_lng=payload.dropoff_lng,
            recipient_name=payload.recipient_name,
            recipient_phone=payload.recipient_phone,
            note=payload.note,
            items=[OrderItem(**line) for line in lines],
            # Seed the timeline in the constructor so the collection is loaded
            # before the flush — appending to an unloaded collection on a freshly
            # persisted order would emit a lazy load in this async session.
            events=[OrderEvent(status=OrderStatus.PLACED, note="Order placed")],
        )
        order = await self._orders.add(order)

        # Take the stock off the shelf. After the order exists, so a failure
        # between the two leaves the count high rather than selling goods that
        # were never ordered — and only here, never in a quote.
        for variant, quantity in reserved:
            variant.stock = max(0, (variant.stock or 0) - quantity)

        # Charge the whole basket (goods + delivery) up front, keyed to the order.
        payment = await self._payments.charge(
            order_id=order.id,
            method=payload.payment_method,
            amount=total,
            payer_email=_payer_email(customer),
            momo=momo,
        )
        order.payment_status = payment.status
        await self._notify_seller_of_order(store, order)
        return order

    async def _notify_seller_of_order(self, store: Store, order: Order) -> None:
        """Email + SMS the store's seller that an order landed. Best-effort."""
        if self._seller_notifier is None or self._accounts is None:
            return
        seller = await self._accounts.get(store.seller_id)
        if seller is None:  # pragma: no cover - store FK guarantees a seller
            return
        await self._seller_notifier.notify_new_order(
            email=seller.email, phone=seller.phone, order=order
        )

    # -- customer: reads + cancel ----------------------------------------

    async def get_for_customer(
        self, customer_id: uuid.UUID, order_id: uuid.UUID
    ) -> Order:
        order = await self._orders.get_full(order_id)
        if order is None or order.customer_id != customer_id:
            raise NotFoundError("Order not found.")
        return order

    async def list_for_customer(
        self, customer_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Order]:
        return await self._orders.list_for_customer(
            customer_id, limit=limit, offset=offset
        )

    async def cancel_for_customer(
        self, customer_id: uuid.UUID, order_id: uuid.UUID
    ) -> Order:
        order = await self.get_for_customer(customer_id, order_id)
        return await self._cancel(order)

    # -- seller: queue + lifecycle ---------------------------------------

    async def list_for_store(
        self,
        store_id: uuid.UUID,
        *,
        status: OrderStatus | None,
        limit: int,
        offset: int,
    ) -> list[Order]:
        return await self._orders.list_for_store(
            store_id, status=status, limit=limit, offset=offset
        )

    async def get_for_store(self, store_id: uuid.UUID, order_id: uuid.UUID) -> Order:
        order = await self._orders.get_full(order_id)
        if order is None or order.store_id != store_id:
            raise NotFoundError("Order not found.")
        return order

    async def advance_by_seller(
        self, store_id: uuid.UUID, order_id: uuid.UUID, target: OrderStatus
    ) -> Order:
        """Move a seller's order forward (accept → preparing → ready) or cancel it."""
        order = await self.get_for_store(store_id, order_id)
        if target is OrderStatus.CANCELLED:
            order = await self._cancel(order)
            await self._notify_customer_of_status(order, OrderStatus.CANCELLED)
            return order
        if target not in ORDER_TRANSITIONS[order.status]:
            raise ConflictError(
                f"An order that is {order.status.value} cannot move to {target.value}."
            )
        order.status = target
        self._record(order, target)
        if target is OrderStatus.READY:
            await self._spawn_delivery(order)
        await self._orders.session.flush()  # populate the new event's created_at
        await self._notify_customer_of_status(order, target)
        return order

    async def _notify_customer_of_status(
        self, order: Order, status: OrderStatus
    ) -> None:
        """Push + inbox the customer that the seller moved their order. The
        rider-driven tail (out for delivery, delivered) is already covered by the
        spawned delivery's own notifications, so only the seller states are here."""
        copy = _ORDER_STATUS_COPY.get(status)
        if copy is None:
            return
        title, body = copy
        await self._notifier.notify_order_status(
            order.customer_id, order, title=title, body=body
        )

    # -- the delivery bridge ---------------------------------------------

    async def _spawn_delivery(self, order: Order) -> None:
        """Book the store→customer delivery and hand off to the dispatch pipeline.

        The customer is the delivery's *sender*, so the order stays in their
        tracking/activity. The delivery is created prepaid (cash method, marked
        paid) because the customer already paid at checkout — this stops the
        delivery flow from charging a second time.
        """
        store = await self._stores.get(order.store_id) if order.store_id else None
        if store is None or not store.is_deliverable:
            raise ValidationError(
                "This store has no pickup location set, so the order can't be dispatched."
            )
        customer = await self._users.get(order.customer_id)
        if customer is None:  # pragma: no cover - customer FK guarantees this
            raise NotFoundError("Customer not found.")

        payload = DeliveryCreate(
            pickup_address=store.address or store.name,
            pickup_lat=store.lat,
            pickup_lng=store.lng,
            dropoff_address=order.dropoff_address,
            dropoff_lat=order.dropoff_lat,
            dropoff_lng=order.dropoff_lng,
            package_size=PackageSize.MEDIUM,
            package_description=f"Order from {store.name}",
            recipient_name=order.recipient_name,
            recipient_phone=order.recipient_phone,
            verification_method=VerificationMethod.NONE,
            payment_method=PaymentMethod.CASH,
        )
        delivery = await self._deliveries.create(customer, payload)
        # The customer already settled at checkout — the delivery leg isn't a
        # second collection, so mark it paid rather than leaving a phantom
        # cash-pending balance against it.
        delivery.payment_status = PaymentStatus.PAID
        order.delivery_id = delivery.id

    # -- effective (display) status --------------------------------------

    def effective_status(self, order: Order) -> OrderStatus:
        """The order's live status, derived from the spawned delivery once one
        exists. The stored column only advances to READY via the seller; the
        rider-driven tail (out for delivery, delivered) is read from the delivery
        so we never duplicate its lifecycle."""
        # Guard on the plain FK column, never the relationship: a freshly built
        # order (just placed) has no loaded ``delivery`` and touching it would
        # emit a lazy load in the sync serialization path.
        if order.status is OrderStatus.CANCELLED or order.delivery_id is None:
            return order.status
        delivery = order.delivery
        if delivery is None:
            return order.status
        d = delivery.status
        if d is DeliveryStatus.DELIVERED:
            return OrderStatus.DELIVERED
        if d in _DELIVERY_ACTIVE:
            return OrderStatus.OUT_FOR_DELIVERY
        # PENDING (still finding a rider) / EXPIRED / CANCELLED: the order is
        # ready and waiting on dispatch.
        return order.status

    def to_read(self, order: Order) -> OrderRead:
        """Serialize an order with its live (delivery-derived) status."""
        read = OrderRead.model_validate(order)
        read.status = self.effective_status(order)
        return read

    # -- internals --------------------------------------------------------

    async def _open_store(self, store_id: uuid.UUID) -> Store:
        store = await self._stores.get_with_items(store_id)
        # is_open_now, not is_open: a store outside its opening hours is shut to
        # customers even though the seller never touched the switch.
        if store is None or not store.is_open_now or store.is_suspended:
            raise NotFoundError("Store not found.")
        return store

    async def _price_lines(
        self, store: Store, lines: list
    ) -> tuple[float, list[dict], list[tuple[StoreItemVariant, int]]]:
        """Validate requested items against the store's catalog and price them.

        Returns the subtotal, the list of OrderItem kwargs (with name, price and
        chosen options snapshotted, so a later catalog edit can't retroactively
        change an order), and the stock to take off the shelf — which the caller
        applies only when the order is actually placed, never when it is quoted.
        """
        by_id: dict[uuid.UUID, StoreItem] = {i.id: i for i in store.items}
        subtotal = 0.0
        out: list[dict] = []
        reserved: list[tuple[StoreItemVariant, int]] = []
        for line in lines:
            item = by_id.get(line.item_id)
            if item is None or not item.is_available:
                raise ValidationError(
                    "One of the items is no longer available. Refresh your cart.",
                    details={"item_id": str(line.item_id)},
                )
            variant = self._resolve_variant(item, line)
            # A variant's price is the one charged; the item's own price is the
            # fallback for the flat items that have no variants.
            unit_price = item.price if variant is None else variant.price
            subtotal += unit_price * line.quantity
            out.append(
                {
                    "store_item_id": item.id,
                    "variant_id": None if variant is None else variant.id,
                    "name": item.name,
                    "option_values": {} if variant is None else dict(variant.option_values),
                    "unit_price": unit_price,
                    "quantity": line.quantity,
                }
            )
            if variant is not None and variant.stock is not None:
                reserved.append((variant, line.quantity))
        return subtotal, out, reserved

    def _resolve_variant(self, item: StoreItem, line) -> StoreItemVariant | None:
        """Which combination this line is for, if the item has any.

        Three refusals, each a different mistake: picking a variant of a flat
        item, picking none of an item that has them, and picking one that is
        retired, sold out, or belongs to a different item entirely.
        """
        active = [v for v in item.variants if v.is_active]
        if not active:
            if line.variant_id is not None:
                raise ValidationError(
                    f"“{item.name}” doesn't come in options.",
                    details={"item_id": str(item.id)},
                )
            return None

        # A flat item that counts its stock has one variant with nothing to
        # choose (see the stores models docstring). It resolves implicitly, so a
        # cart line that names only the item — every client built before the
        # seller started counting — still checks out, and still decrements.
        counter = item.stock_variant
        if counter is not None:
            if line.variant_id not in (None, counter.id):
                raise ValidationError(
                    f"“{item.name}” doesn't come in options.",
                    details={"item_id": str(item.id)},
                )
            self._check_stock(item, counter, line.quantity)
            return counter

        if line.variant_id is None:
            raise ValidationError(
                f"Choose an option for “{item.name}”.",
                details={"item_id": str(item.id)},
            )
        variant = next((v for v in active if v.id == line.variant_id), None)
        if variant is None:
            raise ValidationError(
                "One of the options is no longer available. Refresh your cart.",
                details={"item_id": str(item.id)},
            )
        self._check_stock(item, variant, line.quantity)
        return variant

    def _check_stock(
        self, item: StoreItem, variant: StoreItemVariant, quantity: int
    ) -> None:
        """Refuse a line asking for more than is left, saying how many that is.

        "Out of stock" when two are left and three were asked for sends the
        customer away from a sale they would have taken.
        """
        if variant.stock is None or variant.stock >= quantity:
            return
        # The stock counter has no label, so naming it would read as "“Fridge ·
        # ” is sold out" — for a flat item the item's own name is the whole name.
        what = f"{item.name} · {variant.label}" if variant.label else item.name
        raise ValidationError(
            f"Only {variant.stock} left of “{what}”."
            if variant.stock
            else f"“{what}” is sold out.",
            details={"item_id": str(item.id), "variant_id": str(variant.id)},
        )

    async def _delivery_fare(
        self, store: Store, dropoff_lat: float, dropoff_lng: float
    ) -> tuple[float, float]:
        """(distance_km, delivery_fare) for the store→dropoff leg."""
        if not store.is_deliverable:
            raise ValidationError("This store isn't set up for delivery yet.")
        origin = GeoPoint(store.lat, store.lng, store.address or store.name)
        destination = GeoPoint(dropoff_lat, dropoff_lng, "")
        distance_km = await self._geo.distance_km(origin, destination)
        fare = self._pricing.quote(distance_km).total_fare
        return distance_km, fare

    async def _resolve_momo(
        self, customer_id: uuid.UUID, payment_method_id: uuid.UUID | None
    ) -> SavedPaymentMethod | None:
        if payment_method_id is None:
            return None
        method = await self._payment_methods.get_for_user(
            payment_method_id, customer_id
        )
        if method is None:
            raise NotFoundError("Payment method not found.")
        return method

    async def _cancel(self, order: Order) -> Order:
        if order.status not in ORDER_CANCELLABLE_STATUSES:
            raise ConflictError(
                f"An order that is {order.status.value} can no longer be cancelled."
            )
        order.status = OrderStatus.CANCELLED
        # Refund a paid order. There is no Paystack refund webhook yet (see
        # ARCHITECTURE.md), so this records the intent the same way disputes do.
        if order.payment_status is PaymentStatus.PAID:
            order.payment_status = PaymentStatus.REFUNDED
        await self._restock(order)
        self._record(order, OrderStatus.CANCELLED, note="Order cancelled")
        await self._orders.session.flush()  # populate the new event's created_at
        return order

    async def _restock(self, order: Order) -> None:
        """Put a cancelled order's goods back on the shelf.

        Only for lines that named a variant whose stock is being counted — an
        untracked variant has no number to give back, and a line whose variant
        has since been deleted has nowhere to put it.
        """
        for line in order.items:
            if line.variant_id is None:
                continue
            variant = await self._orders.session.get(
                StoreItemVariant, line.variant_id
            )
            if variant is not None and variant.stock is not None:
                variant.stock += line.quantity

    def _record(
        self, order: Order, status: OrderStatus, *, note: str | None = None
    ) -> None:
        order.events.append(OrderEvent(status=status, note=note))
