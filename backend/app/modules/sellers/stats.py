"""The seller dashboard's overview figures.

One read-only endpoint behind one screen, so its shapes and its queries live
together rather than being split across a schemas/service/repository trio that
nothing else would ever import.

Two decisions worth knowing before reading the numbers:

* **Revenue is the item subtotal, not the order total.** The delivery fare on an
  order is the rider's and the platform's; showing it as a shop's takings would
  overstate every figure on the page, and by a share that grows with distance.
* **Cancelled orders count as orders and not as revenue.** They happened — a
  dashboard that hides them hides the problem — but no money changed hands.

Buckets are cut in Python rather than in SQL. Postgres wants ``date_trunc`` and
the SQLite the tests run on wants ``strftime``; one branch per grouping is three
ways for the two to drift, and a year of a single store's orders is a small
enough result set to fold in memory.
"""
from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.enums import OrderStatus
from app.modules.orders.models import Order, OrderItem
from app.modules.stores.models import StoreItem, StoreItemVariant
from app.modules.stores.repository import StoreItemVariantRepository

# How far back the two time series reach. A year of months is what makes a
# seasonal shop legible; two weeks of days is what makes last Tuesday legible.
_MONTHS = 12
_DAYS = 14


class MoneyPoint(BaseModel):
    """One month of takings, keyed ``YYYY-MM``."""

    month: str
    total: float


class DayPoint(BaseModel):
    """One day of trading, keyed ``YYYY-MM-DD``."""

    day: str
    orders: int
    total: float


class TopItem(BaseModel):
    name: str
    # "" for a flat item; "Large" for one that comes in options.
    option: str
    quantity: int
    revenue: float


class LowStockRow(BaseModel):
    item_id: uuid.UUID
    variant_id: uuid.UUID
    name: str
    option: str
    stock: int
    threshold: int


class RevenueSummary(BaseModel):
    today: float
    month: float
    all_time: float
    # Percentage change against the same number of days in the previous month,
    # or None in the first month of trading, when there is nothing to compare
    # against and "+100%" would be a fiction.
    change: float | None = None


class OrderSummary(BaseModel):
    total: int
    today: int
    # Anything still to be worked: placed through out_for_delivery.
    active: int


class CatalogSummary(BaseModel):
    items: int
    hidden: int
    variants: int


class SellerStats(BaseModel):
    revenue: RevenueSummary
    orders: OrderSummary
    catalog: CatalogSummary
    status_breakdown: dict[str, int]
    revenue_by_month: list[MoneyPoint]
    orders_by_day: list[DayPoint]
    top_items: list[TopItem]
    low_stock: list[LowStockRow]


_ACTIVE = (
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.READY,
    OrderStatus.OUT_FOR_DELIVERY,
)


def _month_key(moment: datetime) -> str:
    return f"{moment.year:04d}-{moment.month:02d}"


def _months_back(today: date, count: int) -> list[str]:
    """The last ``count`` month keys, oldest first, including this one.

    Built by walking backwards from the first of this month so a 31st never
    lands twice on a 30-day month.
    """
    keys: list[str] = []
    cursor = today.replace(day=1)
    for _ in range(count):
        keys.append(f"{cursor.year:04d}-{cursor.month:02d}")
        cursor = (cursor - timedelta(days=1)).replace(day=1)
    return list(reversed(keys))


class SellerStatsService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._variants = StoreItemVariantRepository(session)

    async def for_store(self, store_id: uuid.UUID) -> SellerStats:
        now = datetime.now(UTC)
        # Ghana keeps GMT year-round, so UTC days are local days and no
        # timezone conversion is needed to say "today". If OkadaDrop ever
        # crosses an offset, this is the line that has to learn about it.
        today = now.date()

        rows = await self._order_rows(store_id)
        return SellerStats(
            revenue=self._revenue(rows, today),
            orders=self._orders(rows, today),
            catalog=await self._catalog(store_id),
            status_breakdown=dict(Counter(status.value for _, _, status in rows)),
            revenue_by_month=self._by_month(rows, today),
            orders_by_day=self._by_day(rows, today),
            top_items=await self._top_items(store_id),
            low_stock=await self._low_stock(store_id),
        )

    async def _order_rows(
        self, store_id: uuid.UUID
    ) -> list[tuple[datetime, float, OrderStatus]]:
        """Every order this store ever took, as three columns.

        Three columns rather than whole ORM objects: this is the one query the
        page's totals all fold out of, and an order carries its lines, its
        timeline and its delivery with it.
        """
        result = await self._session.execute(
            select(Order.created_at, Order.item_subtotal, Order.status).where(
                Order.store_id == store_id
            )
        )
        return [(created, subtotal, status) for created, subtotal, status in result]

    @staticmethod
    def _earned(rows, predicate) -> float:
        return round(
            sum(
                subtotal
                for created, subtotal, status in rows
                if status is not OrderStatus.CANCELLED and predicate(created)
            ),
            2,
        )

    def _revenue(self, rows, today: date) -> RevenueSummary:
        month_start = today.replace(day=1)
        previous_start = (month_start - timedelta(days=1)).replace(day=1)
        elapsed = today.day  # how much of this month we can fairly compare

        this_month = self._earned(rows, lambda d: d.date() >= month_start)
        # The same slice of last month, not all of it — comparing three days
        # against thirty-one reads as a collapse in trade every single month.
        last_month = self._earned(
            rows,
            lambda d: previous_start <= d.date() < month_start
            and d.day <= elapsed,
        )

        change: float | None = None
        if last_month > 0:
            change = round((this_month - last_month) / last_month * 100, 1)

        return RevenueSummary(
            today=self._earned(rows, lambda d: d.date() == today),
            month=this_month,
            all_time=self._earned(rows, lambda _: True),
            change=change,
        )

    @staticmethod
    def _orders(rows, today: date) -> OrderSummary:
        return OrderSummary(
            total=len(rows),
            today=sum(1 for created, _, _ in rows if created.date() == today),
            active=sum(1 for _, _, status in rows if status in _ACTIVE),
        )

    def _by_month(self, rows, today: date) -> list[MoneyPoint]:
        wanted = _months_back(today, _MONTHS)
        totals: dict[str, float] = defaultdict(float)
        for created, subtotal, status in rows:
            if status is OrderStatus.CANCELLED:
                continue
            totals[_month_key(created)] += subtotal
        # Every month in the window, including the empty ones: a chart that
        # silently drops a quiet August draws a line straight through it.
        return [
            MoneyPoint(month=key, total=round(totals.get(key, 0.0), 2))
            for key in wanted
        ]

    def _by_day(self, rows, today: date) -> list[DayPoint]:
        wanted = [today - timedelta(days=offset) for offset in range(_DAYS - 1, -1, -1)]
        counts: dict[date, int] = defaultdict(int)
        totals: dict[date, float] = defaultdict(float)
        for created, subtotal, status in rows:
            day = created.date()
            if day < wanted[0]:
                continue
            counts[day] += 1
            if status is not OrderStatus.CANCELLED:
                totals[day] += subtotal
        return [
            DayPoint(
                day=day.isoformat(),
                orders=counts.get(day, 0),
                total=round(totals.get(day, 0.0), 2),
            )
            for day in wanted
        ]

    async def _top_items(self, store_id: uuid.UUID, *, limit: int = 5) -> list[TopItem]:
        """Best sellers by money taken, split by variant.

        Grouped by (name, variant) rather than by name alone so a shop selling
        one dish in two portions can see which portion is carrying it.
        """
        sold = func.sum(OrderItem.quantity)
        earned = func.sum(OrderItem.unit_price * OrderItem.quantity)
        result = await self._session.execute(
            select(OrderItem.name, OrderItem.variant_id, sold, earned)
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                Order.store_id == store_id,
                Order.status != OrderStatus.CANCELLED,
            )
            .group_by(OrderItem.name, OrderItem.variant_id)
            .order_by(earned.desc())
            .limit(limit)
        )
        rows = result.all()

        # The option label comes from the line's own snapshot, so an order still
        # reads correctly after the variant was renamed or deleted. One extra
        # query for at most `limit` ids.
        labels: dict[uuid.UUID, str] = {}
        variant_ids = [row[1] for row in rows if row[1] is not None]
        if variant_ids:
            snapshots = await self._session.execute(
                select(OrderItem.variant_id, OrderItem.option_values).where(
                    OrderItem.variant_id.in_(variant_ids)
                )
            )
            for variant_id, option_values in snapshots:
                if variant_id not in labels:
                    labels[variant_id] = " · ".join(
                        str(value) for value in (option_values or {}).values() if value
                    )

        return [
            TopItem(
                name=name,
                option=labels.get(variant_id, "") if variant_id else "",
                quantity=int(quantity or 0),
                revenue=round(float(revenue or 0.0), 2),
            )
            for name, variant_id, quantity, revenue in rows
        ]

    async def _low_stock(self, store_id: uuid.UUID) -> list[LowStockRow]:
        pairs = await self._variants.list_low_stock(store_id)
        return [
            LowStockRow(
                item_id=item.id,
                variant_id=variant.id,
                name=item.name,
                option=variant.label,
                stock=variant.stock or 0,
                threshold=item.low_stock_at,
            )
            for item, variant in pairs
        ]

    async def _catalog(self, store_id: uuid.UUID) -> CatalogSummary:
        items = await self._session.execute(
            select(
                func.count(StoreItem.id),
                func.sum(case((StoreItem.is_available.is_(False), 1), else_=0)),
            ).where(StoreItem.store_id == store_id)
        )
        total, hidden = items.one()
        variants = await self._session.execute(
            select(func.count(StoreItemVariant.id))
            .join(StoreItem, StoreItem.id == StoreItemVariant.item_id)
            # Options the seller offers, so not the stock counters: a flat item
            # that started counting has not grown an option to choose from.
            .where(
                StoreItem.store_id == store_id,
                StoreItemVariant.is_default.is_(False),
            )
        )
        return CatalogSummary(
            items=int(total or 0),
            hidden=int(hidden or 0),
            variants=int(variants.scalar() or 0),
        )
