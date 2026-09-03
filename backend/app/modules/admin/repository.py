"""Cross-cutting read queries for the admin console.

Unlike the per-module repositories, these deliberately reach across aggregates
(a delivery *and* its two users, a rider *and* their documents *and* their
earnings) — that join is exactly what a platform-wide operator view is for. Kept
here rather than in the feature repositories so no owner-scoped path can
accidentally grow an unscoped query.
"""
from __future__ import annotations

import uuid
from collections.abc import Collection
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased, selectinload

from app.modules.deliveries.models import Delivery, DeliveryStop
from app.modules.disputes.models import RiderDispute
from app.modules.enums import (
    DISPUTE_CLOSED_STATUSES,
    DeliveryStatus,
    DocumentStatus,
    DocumentType,
    UserRole,
)
from app.modules.notifications.models import DeviceToken
from app.modules.payment_methods.models import SavedPaymentMethod
from app.modules.riders.models import Rider, RiderShift
from app.modules.users.models import User, UserModerationEvent
from app.modules.verification.models import RiderDocument

# A rider is actively carrying out a delivery in these states.
ACTIVE_STATUSES = (
    DeliveryStatus.ACCEPTED,
    DeliveryStatus.PICKED_UP,
    DeliveryStatus.IN_TRANSIT,
)

# Everything still on the board: waiting for a rider, or on one. The four states
# a dispatcher can still do something about.
OPEN_STATUSES = (DeliveryStatus.PENDING, *ACTIVE_STATUSES)

#: One status, several, or no filter at all.
DeliveryStatusFilter = DeliveryStatus | Collection[DeliveryStatus] | None


class AdminRepository:
    def __init__(self, session) -> None:  # AsyncSession
        self.session = session

    # --- Metrics ----------------------------------------------------------

    async def delivery_status_counts(self) -> dict[DeliveryStatus, int]:
        result = await self.session.execute(
            select(Delivery.status, func.count(Delivery.id)).group_by(Delivery.status)
        )
        return {status: int(count) for status, count in result.all()}

    async def deliveries_since(self, since: datetime) -> int:
        result = await self.session.execute(
            select(func.count(Delivery.id)).where(Delivery.created_at >= since)
        )
        return int(result.scalar_one())

    async def revenue(self, *, since: datetime | None = None) -> tuple[float, int]:
        """(total fare, count) over *delivered* orders, optionally since a time."""
        stmt = select(
            func.coalesce(func.sum(Delivery.total_fare), 0.0),
            func.count(Delivery.id),
        ).where(Delivery.status == DeliveryStatus.DELIVERED)
        if since is not None:
            stmt = stmt.where(Delivery.created_at >= since)
        total, count = (await self.session.execute(stmt)).one()
        return float(total), int(count)

    async def user_role_counts(self) -> dict[UserRole, int]:
        result = await self.session.execute(
            select(User.role, func.count(User.id)).group_by(User.role)
        )
        return {role: int(count) for role, count in result.all()}

    async def banned_user_count(self) -> int:
        result = await self.session.execute(
            select(func.count(User.id)).where(User.is_banned.is_(True))
        )
        return int(result.scalar_one())

    async def users_since(self, since: datetime) -> int:
        result = await self.session.execute(
            select(func.count(User.id)).where(User.created_at >= since)
        )
        return int(result.scalar_one())

    async def online_rider_count(self) -> int:
        result = await self.session.execute(
            select(func.count(Rider.id)).where(Rider.is_online.is_(True))
        )
        return int(result.scalar_one())

    async def open_dispute_count(self) -> int:
        """Rider disputes still awaiting operator action (not resolved/dismissed)."""
        result = await self.session.execute(
            select(func.count(RiderDispute.id)).where(
                RiderDispute.status.notin_(DISPUTE_CLOSED_STATUSES)
            )
        )
        return int(result.scalar_one())

    # --- Live orders ------------------------------------------------------

    async def count_deliveries(
        self, *, status: DeliveryStatusFilter, query: str | None
    ) -> int:
        # Must join and filter identically to ``list_deliveries`` — the search
        # spans sender/rider names, so a count that omitted those joins would
        # undercount the page total and break pagination.
        sender = aliased(User)
        rider = aliased(User)
        stmt = (
            select(func.count(Delivery.id))
            .join(sender, Delivery.sender_id == sender.id, isouter=True)
            .join(rider, Delivery.rider_id == rider.id, isouter=True)
        )
        stmt = self._apply_delivery_filters(
            stmt, status=status, query=query, sender=sender, rider=rider
        )
        return int((await self.session.execute(stmt)).scalar_one())

    async def list_deliveries(
        self,
        *,
        status: DeliveryStatusFilter,
        query: str | None,
        limit: int,
        offset: int,
    ) -> list[tuple[Delivery, User | None, User | None, int]]:
        """Orders newest-first, each with its sender, rider and stop count."""
        sender = aliased(User)
        rider = aliased(User)
        stop_count = (
            select(func.count(DeliveryStop.id))
            .where(DeliveryStop.delivery_id == Delivery.id)
            .scalar_subquery()
        )
        stmt = (
            select(Delivery, sender, rider, stop_count)
            .join(sender, Delivery.sender_id == sender.id, isouter=True)
            .join(rider, Delivery.rider_id == rider.id, isouter=True)
            .order_by(Delivery.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        stmt = self._apply_delivery_filters(
            stmt, status=status, query=query, sender=sender, rider=rider
        )
        result = await self.session.execute(stmt)
        return [(d, s, r, int(c)) for d, s, r, c in result.all()]

    async def get_delivery(
        self, delivery_id: uuid.UUID
    ) -> tuple[Delivery, User | None, User | None, int] | None:
        delivery = (
            await self.session.execute(
                select(Delivery)
                .where(Delivery.id == delivery_id)
                .options(
                    selectinload(Delivery.events), selectinload(Delivery.stops)
                )
                # Without this, a row already in this session's identity map is
                # returned with the collections it had when it was first loaded
                # — so a detail view rendered straight after a write (the
                # console's assign and unassign both do exactly that) shows the
                # delivery without the event that just happened.
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if delivery is None:
            return None
        sender = await self.session.get(User, delivery.sender_id)
        rider = (
            await self.session.get(User, delivery.rider_id)
            if delivery.rider_id is not None
            else None
        )
        return delivery, sender, rider, len(delivery.stops)

    def _apply_delivery_filters(
        self, stmt, *, status, query, sender=None, rider=None
    ):
        if status is not None:
            # One status or several. The console asks both questions: "show me
            # cancelled jobs" is a single value, while the board's "everything
            # still open" and the exceptions view's buckets are sets — and
            # answering those by calling this four times would paginate four
            # separate lists that cannot be merged into one ordered page.
            if isinstance(status, DeliveryStatus):
                stmt = stmt.where(Delivery.status == status)
            else:
                stmt = stmt.where(Delivery.status.in_(list(status)))
        if query:
            like = f"%{query.strip()}%"
            conditions = [
                Delivery.pickup_address.ilike(like),
                Delivery.dropoff_address.ilike(like),
                Delivery.recipient_name.ilike(like),
                Delivery.recipient_phone.ilike(like),
            ]
            if sender is not None:
                conditions += [sender.name.ilike(like), sender.phone.ilike(like)]
            if rider is not None:
                conditions += [rider.name.ilike(like), rider.phone.ilike(like)]
            stmt = stmt.where(or_(*conditions))
        return stmt

    # --- Drivers ----------------------------------------------------------

    async def count_drivers(self, *, query: str | None) -> int:
        stmt = select(func.count(User.id)).where(User.role == UserRole.RIDER)
        stmt = self._apply_driver_filter(stmt, query)
        return int((await self.session.execute(stmt)).scalar_one())

    async def list_drivers(
        self, *, query: str | None, limit: int, offset: int
    ) -> list[tuple[User, Rider | None]]:
        stmt = (
            select(User, Rider)
            .join(Rider, Rider.user_id == User.id, isouter=True)
            .where(User.role == UserRole.RIDER)
            .order_by(User.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        stmt = self._apply_driver_filter(stmt, query)
        result = await self.session.execute(stmt)
        return [(u, r) for u, r in result.all()]

    async def get_driver(
        self, user_id: uuid.UUID
    ) -> tuple[User, Rider | None] | None:
        user = await self.session.get(User, user_id)
        if user is None:
            return None
        rider = (
            await self.session.execute(
                select(Rider).where(Rider.user_id == user_id)
            )
        ).scalar_one_or_none()
        return user, rider

    def _apply_driver_filter(self, stmt, query: str | None):
        if query:
            like = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(User.name.ilike(like), User.phone.ilike(like))
            )
        return stmt

    def add_moderation_event(
        self, *, user_id: uuid.UUID, action: str, reason: str | None, actor: str
    ) -> UserModerationEvent:
        """Append one entry to the moderation log (never updated or deleted).

        Role-agnostic: the same log backs rider and sender moderation.
        """
        event = UserModerationEvent(
            user_id=user_id, action=action, reason=reason, actor=actor
        )
        self.session.add(event)
        return event

    async def moderation_history(
        self, user_id: uuid.UUID, *, limit: int
    ) -> list[UserModerationEvent]:
        """A user's moderation events, newest first."""
        result = await self.session.execute(
            select(UserModerationEvent)
            .where(UserModerationEvent.user_id == user_id)
            .order_by(UserModerationEvent.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def documents_by_user(
        self, user_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[RiderDocument]]:
        """All verification documents for the given users, grouped by user."""
        if not user_ids:
            return {}
        result = await self.session.execute(
            select(RiderDocument)
            .where(RiderDocument.user_id.in_(user_ids))
            .order_by(RiderDocument.created_at)
        )
        grouped: dict[uuid.UUID, list[RiderDocument]] = {}
        for doc in result.scalars().all():
            grouped.setdefault(doc.user_id, []).append(doc)
        return grouped

    async def document_status_rows(
        self,
    ) -> list[tuple[uuid.UUID, DocumentType, DocumentStatus]]:
        """Every document's ``(user_id, type, status)`` — the only columns the
        review-backlog derivation needs. Projecting these three instead of
        hydrating full ORM rows keeps the overview's whole-table read cheap.
        """
        result = await self.session.execute(
            select(RiderDocument.user_id, RiderDocument.type, RiderDocument.status)
        )
        return [(uid, dtype, status) for uid, dtype, status in result.all()]

    async def earnings_by_rider(
        self, rider_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, tuple[int, float]]:
        """(completed count, total fare) per rider over delivered orders."""
        if not rider_ids:
            return {}
        result = await self.session.execute(
            select(
                Delivery.rider_id,
                func.count(Delivery.id),
                func.coalesce(func.sum(Delivery.total_fare), 0.0),
            )
            .where(
                Delivery.rider_id.in_(rider_ids),
                Delivery.status == DeliveryStatus.DELIVERED,
            )
            .group_by(Delivery.rider_id)
        )
        return {
            rider_id: (int(count), float(total))
            for rider_id, count, total in result.all()
        }

    async def hourly_earnings_by_rider(
        self, rider_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, float]:
        """Total wages from completed (closed) shifts, per rider."""
        if not rider_ids:
            return {}
        result = await self.session.execute(
            select(RiderShift.user_id, func.coalesce(func.sum(RiderShift.earnings), 0.0))
            .where(
                RiderShift.user_id.in_(rider_ids),
                RiderShift.ended_at.is_not(None),
            )
            .group_by(RiderShift.user_id)
        )
        return {user_id: float(total) for user_id, total in result.all()}

    # --- Users (senders) --------------------------------------------------
    # The customer side of the marketplace. Riders are served by the driver
    # queries above; keeping the two rosters apart means each can carry the
    # columns that actually mean something for that role.

    async def count_senders(self, *, query: str | None, banned: bool | None) -> int:
        stmt = select(func.count(User.id)).where(User.role == UserRole.SENDER)
        stmt = self._apply_sender_filter(stmt, query=query, banned=banned)
        return int((await self.session.execute(stmt)).scalar_one())

    async def list_senders(
        self, *, query: str | None, banned: bool | None, limit: int, offset: int
    ) -> list[User]:
        stmt = (
            select(User)
            .where(User.role == UserRole.SENDER)
            .order_by(User.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        stmt = self._apply_sender_filter(stmt, query=query, banned=banned)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_user(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    def _apply_sender_filter(self, stmt, *, query: str | None, banned: bool | None):
        # Shared by ``count_senders`` and ``list_senders`` for the same reason the
        # delivery filter is: a total computed under different predicates than the
        # page it describes breaks the pager.
        if query:
            like = f"%{query.strip()}%"
            stmt = stmt.where(or_(User.name.ilike(like), User.phone.ilike(like)))
        if banned is not None:
            stmt = stmt.where(User.is_banned.is_(banned))
        return stmt

    async def order_stats_by_sender(
        self, user_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, dict[DeliveryStatus, tuple[int, float]]]:
        """(count, fare total) per status, per sender — one grouped query for the
        whole page rather than a per-row round trip."""
        if not user_ids:
            return {}
        result = await self.session.execute(
            select(
                Delivery.sender_id,
                Delivery.status,
                func.count(Delivery.id),
                func.coalesce(func.sum(Delivery.total_fare), 0.0),
            )
            .where(Delivery.sender_id.in_(user_ids))
            .group_by(Delivery.sender_id, Delivery.status)
        )
        stats: dict[uuid.UUID, dict[DeliveryStatus, tuple[int, float]]] = {}
        for sender_id, status, count, total in result.all():
            stats.setdefault(sender_id, {})[status] = (int(count), float(total))
        return stats

    async def last_order_by_sender(
        self, user_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, datetime]:
        if not user_ids:
            return {}
        result = await self.session.execute(
            select(Delivery.sender_id, func.max(Delivery.created_at))
            .where(Delivery.sender_id.in_(user_ids))
            .group_by(Delivery.sender_id)
        )
        return {sender_id: at for sender_id, at in result.all() if at is not None}

    async def dispute_counts_by_sender(
        self, user_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, int]:
        """How many disputes each sender has filed."""
        if not user_ids:
            return {}
        result = await self.session.execute(
            select(RiderDispute.sender_id, func.count(RiderDispute.id))
            .where(RiderDispute.sender_id.in_(user_ids))
            .group_by(RiderDispute.sender_id)
        )
        return {sender_id: int(count) for sender_id, count in result.all()}

    async def recent_deliveries_for_sender(
        self, user_id: uuid.UUID, *, limit: int
    ) -> list[tuple[Delivery, User | None]]:
        """A sender's most recent orders, newest first, each with its rider."""
        rider = aliased(User)
        result = await self.session.execute(
            select(Delivery, rider)
            .join(rider, Delivery.rider_id == rider.id, isouter=True)
            .where(Delivery.sender_id == user_id)
            .order_by(Delivery.created_at.desc())
            .limit(limit)
        )
        return [(d, r) for d, r in result.all()]

    async def payment_methods_for_user(
        self, user_id: uuid.UUID
    ) -> list[SavedPaymentMethod]:
        result = await self.session.execute(
            select(SavedPaymentMethod)
            .where(SavedPaymentMethod.user_id == user_id)
            .order_by(
                SavedPaymentMethod.is_default.desc(), SavedPaymentMethod.created_at
            )
        )
        return list(result.scalars().all())

    async def devices_for_user(self, user_id: uuid.UUID) -> list[DeviceToken]:
        result = await self.session.execute(
            select(DeviceToken)
            .where(DeviceToken.user_id == user_id)
            .order_by(DeviceToken.created_at.desc())
        )
        return list(result.scalars().all())
