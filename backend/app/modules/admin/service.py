"""Admin console business logic — composes the cross-aggregate reads into the
shapes the dashboard renders, and derives each driver's verification state from
their documents (reusing the verification module's single source of truth)."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from app.core.exceptions import NotFoundError
from app.modules.admin.repository import (
    ACTIVE_STATUSES,
    AdminRepository,
    DeliveryStatusFilter,
)
from app.modules.admin.schemas import (
    AdminDeliveryDetail,
    AdminDeliveryEvent,
    AdminDeliveryPage,
    AdminDeliveryRead,
    AdminDriverDocument,
    AdminDriverPage,
    AdminDriverRead,
    AdminModerationEvent,
    AdminOverview,
    AdminUserDetail,
    AdminUserDevice,
    AdminUserOrder,
    AdminUserPage,
    AdminUserPaymentMethod,
    AdminUserRead,
)
from app.modules.deliveries.models import Delivery
from app.modules.enums import (
    DeliveryStatus,
    DocumentStatus,
    DocumentType,
    UserRole,
    VerificationStatus,
)
from app.modules.notifications.models import DeviceToken
from app.modules.payment_methods.models import SavedPaymentMethod
from app.modules.riders.models import Rider
from app.modules.users.models import User
from app.modules.verification.models import RiderDocument
from app.modules.verification.service import derive_status


class _DocStatus(NamedTuple):
    """The slice of a document ``derive_status`` reads — its type and status.

    Lets the overview derive the review backlog from a narrow projection rather
    than fully-hydrated ``RiderDocument`` rows, while reusing that one helper.
    """

    type: DocumentType
    status: DocumentStatus


def _start_of_today() -> datetime:
    now = datetime.now(UTC)
    return now - timedelta(
        hours=now.hour, minutes=now.minute, seconds=now.second, microseconds=now.microsecond
    )


def _mask_phone(phone: str) -> str:
    """``+233241234567`` → ``+233•••••4567``.

    An operator needs to recognise which MoMo account is on file and tell two
    apart; they never need to be able to read one out. Short values are masked
    harder rather than leaking proportionally more of themselves.
    """
    if len(phone) <= 8:
        return "•" * max(len(phone) - 2, 0) + phone[-2:]
    return phone[:4] + "•" * (len(phone) - 8) + phone[-4:]


class AdminService:
    def __init__(self, repository: AdminRepository) -> None:
        self._repo = repository

    # --- Overview ---------------------------------------------------------

    async def overview(self) -> AdminOverview:
        counts = await self._repo.delivery_status_counts()
        today = _start_of_today()

        def c(status: DeliveryStatus) -> int:
            return counts.get(status, 0)

        active = sum(c(s) for s in ACTIVE_STATUSES)
        total_deliveries = sum(counts.values())

        revenue_total, delivered_count = await self._repo.revenue()
        revenue_today, _ = await self._repo.revenue(since=today)
        deliveries_today = await self._repo.deliveries_since(today)

        roles = await self._repo.user_role_counts()
        online_riders = await self._repo.online_rider_count()
        open_disputes = await self._repo.open_dispute_count()
        new_users_today = await self._repo.users_since(today)
        banned_users = await self._repo.banned_user_count()

        # Derive the verification backlog from every document on file. We read a
        # narrow (user_id, type, status) projection and feed it through the same
        # ``derive_status`` the rest of the app uses, so the definition of the
        # backlog stays in one place.
        rows = await self._repo.document_status_rows()
        by_user: dict[uuid.UUID, list[_DocStatus]] = {}
        for user_id, doc_type, status in rows:
            by_user.setdefault(user_id, []).append(_DocStatus(doc_type, status))
        pending = action_needed = 0
        for user_docs in by_user.values():
            state = derive_status(user_docs)
            if state is VerificationStatus.PENDING:
                pending += 1
            elif state is VerificationStatus.ACTION_NEEDED:
                action_needed += 1

        return AdminOverview(
            total_deliveries=total_deliveries,
            pending_deliveries=c(DeliveryStatus.PENDING),
            active_deliveries=active,
            delivered_deliveries=c(DeliveryStatus.DELIVERED),
            cancelled_deliveries=c(DeliveryStatus.CANCELLED),
            expired_deliveries=c(DeliveryStatus.EXPIRED),
            deliveries_today=deliveries_today,
            status_breakdown={s.value: counts.get(s, 0) for s in DeliveryStatus},
            revenue_total=round(revenue_total, 2),
            revenue_today=round(revenue_today, 2),
            average_fare=round(revenue_total / delivered_count, 2) if delivered_count else 0.0,
            total_users=sum(roles.values()),
            total_senders=roles.get(UserRole.SENDER, 0),
            total_riders=roles.get(UserRole.RIDER, 0),
            online_riders=online_riders,
            new_users_today=new_users_today,
            banned_users=banned_users,
            pending_verifications=pending,
            action_needed_drivers=action_needed,
            open_disputes=open_disputes,
        )

    # --- Live orders ------------------------------------------------------

    async def list_deliveries(
        self,
        *,
        status: DeliveryStatusFilter,
        query: str | None,
        limit: int,
        offset: int,
    ) -> AdminDeliveryPage:
        total = await self._repo.count_deliveries(status=status, query=query)
        rows = await self._repo.list_deliveries(
            status=status, query=query, limit=limit, offset=offset
        )
        return AdminDeliveryPage(
            total=total,
            items=[self._delivery_row(d, s, r, sc) for d, s, r, sc in rows],
        )

    async def get_delivery(self, delivery_id: uuid.UUID) -> AdminDeliveryDetail:
        found = await self._repo.get_delivery(delivery_id)
        if found is None:
            raise NotFoundError("Delivery not found.")
        delivery, sender, rider, stop_count = found
        base = self._delivery_row(delivery, sender, rider, stop_count)
        return AdminDeliveryDetail(
            **base.model_dump(),
            base_fare=delivery.base_fare,
            distance_km=delivery.distance_km,
            distance_fee=delivery.distance_fee,
            service_fee=delivery.service_fee,
            package_description=delivery.package_description,
            events=[AdminDeliveryEvent.model_validate(e) for e in delivery.events],
        )

    @staticmethod
    def _delivery_row(
        delivery: Delivery, sender: User | None, rider: User | None, stop_count: int
    ) -> AdminDeliveryRead:
        return AdminDeliveryRead(
            id=delivery.id,
            status=delivery.status,
            order_group_id=delivery.order_group_id,
            pickup_address=delivery.pickup_address,
            pickup_lat=delivery.pickup_lat,
            pickup_lng=delivery.pickup_lng,
            dropoff_address=delivery.dropoff_address,
            dropoff_lat=delivery.dropoff_lat,
            dropoff_lng=delivery.dropoff_lng,
            stop_count=stop_count,
            package_size=delivery.package_size,
            recipient_name=delivery.recipient_name,
            recipient_phone=delivery.recipient_phone,
            scheduled_at=delivery.scheduled_at,
            total_fare=delivery.total_fare,
            payment_method=delivery.payment_method,
            payment_status=delivery.payment_status,
            rating=delivery.rating,
            sender_id=delivery.sender_id,
            sender_name=sender.name if sender else None,
            sender_phone=sender.phone if sender else None,
            rider_id=delivery.rider_id,
            rider_name=rider.name if rider else None,
            rider_phone=rider.phone if rider else None,
            created_at=delivery.created_at,
        )

    # --- Drivers ----------------------------------------------------------

    async def list_drivers(
        self, *, query: str | None, limit: int, offset: int
    ) -> AdminDriverPage:
        total = await self._repo.count_drivers(query=query)
        rows = await self._repo.list_drivers(query=query, limit=limit, offset=offset)
        user_ids = [u.id for u, _ in rows]
        docs = await self._repo.documents_by_user(user_ids)
        earnings = await self._repo.earnings_by_rider(user_ids)
        hourly = await self._repo.hourly_earnings_by_rider(user_ids)
        return AdminDriverPage(
            total=total,
            items=[
                self._driver_row(
                    u, r, docs.get(u.id, []), earnings.get(u.id), hourly.get(u.id, 0.0)
                )
                for u, r in rows
            ],
        )

    async def get_driver(self, user_id: uuid.UUID) -> AdminDriverRead:
        found = await self._repo.get_driver(user_id)
        if found is None or found[0].role is not UserRole.RIDER:
            raise NotFoundError("Driver not found.")
        user, rider = found
        docs = (await self._repo.documents_by_user([user_id])).get(user_id, [])
        earnings = (await self._repo.earnings_by_rider([user_id])).get(user_id)
        hourly = (await self._repo.hourly_earnings_by_rider([user_id])).get(user_id, 0.0)
        return self._driver_row(user, rider, docs, earnings, hourly)

    async def ban_driver(
        self, user_id: uuid.UUID, *, reason: str | None, actor: str = "unknown"
    ) -> AdminDriverRead:
        """Ban a rider from working, and knock them offline immediately.

        Clearing ``is_online`` here stops them being dispatched right away; the
        go-online and offer-accept gates keep them out from then on. Their Redis
        presence key isn't touched (it expires on its own within the TTL), but a
        banned rider can't refresh it by heartbeating back online.

        Appends to the moderation log so the ban survives an unban: the
        ``is_banned`` fields hold only the latest state, the log is the record.
        """
        found = await self._repo.get_driver(user_id)
        if found is None or found[0].role is not UserRole.RIDER:
            raise NotFoundError("Driver not found.")
        user, rider = found
        self._apply_ban(user, banned=True, reason=reason, actor=actor)
        if rider is not None:
            rider.is_online = False
        await self._repo.session.flush()
        return await self.get_driver(user_id)

    async def unban_driver(
        self, user_id: uuid.UUID, *, actor: str = "unknown"
    ) -> AdminDriverRead:
        """Lift a rider's ban so they can work again."""
        found = await self._repo.get_driver(user_id)
        if found is None or found[0].role is not UserRole.RIDER:
            raise NotFoundError("Driver not found.")
        user, _rider = found
        self._apply_ban(user, banned=False, reason=None, actor=actor)
        await self._repo.session.flush()
        return await self.get_driver(user_id)

    def _apply_ban(
        self, user: User, *, banned: bool, reason: str | None, actor: str
    ) -> None:
        """Flip an account's ban flags and append the log entry — the half of
        moderation that is identical for a rider and a sender. The caller flushes,
        so a role-specific side effect (knocking a rider offline) lands in the
        same transaction.

        Appending to the log is what makes a ban survive an unban: the
        ``is_banned`` fields hold only the latest state, the log is the record.
        """
        clean_reason = ((reason or "").strip() or None) if banned else None
        user.is_banned = banned
        user.ban_reason = clean_reason
        user.banned_at = datetime.now(UTC) if banned else None
        self._repo.add_moderation_event(
            user_id=user.id,
            action="ban" if banned else "unban",
            reason=clean_reason,
            actor=actor,
        )

    async def moderation_history(
        self, user_id: uuid.UUID, *, limit: int = 50
    ) -> list[AdminModerationEvent]:
        """A driver's ban/unban history, newest first — the permanent record of
        every moderation decision, which unbanning never erases."""
        found = await self._repo.get_driver(user_id)
        if found is None or found[0].role is not UserRole.RIDER:
            raise NotFoundError("Driver not found.")
        events = await self._repo.moderation_history(user_id, limit=limit)
        return [AdminModerationEvent.model_validate(e) for e in events]

    @staticmethod
    def _driver_row(
        user: User,
        rider: Rider | None,
        documents: list[RiderDocument],
        earnings: tuple[int, float] | None,
        hourly_earned: float = 0.0,
    ) -> AdminDriverRead:
        completed, total = earnings or (0, 0.0)
        return AdminDriverRead(
            user_id=user.id,
            name=user.name,
            phone=user.phone,
            avatar_initial=user.avatar_initial,
            joined_at=user.created_at,
            is_online=rider.is_online if rider else False,
            vehicle=rider.vehicle if rider else None,
            verification_status=derive_status(documents),
            is_banned=user.is_banned,
            ban_reason=user.ban_reason,
            banned_at=user.banned_at,
            waitlisted=rider.waitlisted if rider else False,
            waitlisted_at=rider.waitlisted_at if rider else None,
            region_id=rider.region_id if rider else None,
            completed_deliveries=completed,
            total_earned=round(total, 2),
            hourly_earned=round(hourly_earned, 2),
            documents=[AdminDriverDocument.model_validate(d) for d in documents],
        )

    # --- Users (senders) --------------------------------------------------

    async def list_users(
        self, *, query: str | None, banned: bool | None, limit: int, offset: int
    ) -> AdminUserPage:
        total = await self._repo.count_senders(query=query, banned=banned)
        users = await self._repo.list_senders(
            query=query, banned=banned, limit=limit, offset=offset
        )
        user_ids = [u.id for u in users]
        stats = await self._repo.order_stats_by_sender(user_ids)
        last_orders = await self._repo.last_order_by_sender(user_ids)
        disputes = await self._repo.dispute_counts_by_sender(user_ids)
        return AdminUserPage(
            total=total,
            items=[
                self._user_row(
                    u,
                    stats.get(u.id, {}),
                    last_orders.get(u.id),
                    disputes.get(u.id, 0),
                )
                for u in users
            ],
        )

    async def get_user(self, user_id: uuid.UUID, *, recent: int = 10) -> AdminUserDetail:
        user = await self._require_sender(user_id)
        stats = (await self._repo.order_stats_by_sender([user_id])).get(user_id, {})
        last_order = (await self._repo.last_order_by_sender([user_id])).get(user_id)
        disputes = (await self._repo.dispute_counts_by_sender([user_id])).get(user_id, 0)
        orders = await self._repo.recent_deliveries_for_sender(user_id, limit=recent)
        methods = await self._repo.payment_methods_for_user(user_id)
        devices = await self._repo.devices_for_user(user_id)
        summary = self._user_row(user, stats, last_order, disputes)
        return AdminUserDetail(
            **summary.model_dump(),
            recent_orders=[self._user_order(d, r) for d, r in orders],
            payment_methods=[self._user_payment_method(m) for m in methods],
            devices=[self._user_device(d) for d in devices],
        )

    async def ban_user(
        self, user_id: uuid.UUID, *, reason: str | None, actor: str = "unknown"
    ) -> AdminUserDetail:
        """Suspend a sender's account.

        Unlike a rider ban there is no live state to tear down — a sender holds no
        presence and takes no offers. The bite comes from the sign-in and booking
        gates, which read ``is_banned`` on the way through.
        """
        user = await self._require_sender(user_id)
        self._apply_ban(user, banned=True, reason=reason, actor=actor)
        await self._repo.session.flush()
        return await self.get_user(user_id)

    async def unban_user(
        self, user_id: uuid.UUID, *, actor: str = "unknown"
    ) -> AdminUserDetail:
        """Reinstate a sender so they can sign in and book again."""
        user = await self._require_sender(user_id)
        self._apply_ban(user, banned=False, reason=None, actor=actor)
        await self._repo.session.flush()
        return await self.get_user(user_id)

    async def user_moderation_history(
        self, user_id: uuid.UUID, *, limit: int = 50
    ) -> list[AdminModerationEvent]:
        """A user's ban/unban history, newest first."""
        await self._require_sender(user_id)
        events = await self._repo.moderation_history(user_id, limit=limit)
        return [AdminModerationEvent.model_validate(e) for e in events]

    async def _require_sender(self, user_id: uuid.UUID) -> User:
        """Resolve a sender, refusing rider ids so the two rosters stay disjoint —
        a rider moderated from the wrong tab would skip the rider-only side
        effects (knocking them offline) that ``ban_driver`` performs."""
        user = await self._repo.get_user(user_id)
        if user is None or user.role is not UserRole.SENDER:
            raise NotFoundError("User not found.")
        return user

    @staticmethod
    def _user_row(
        user: User,
        stats: dict[DeliveryStatus, tuple[int, float]],
        last_order_at: datetime | None,
        disputes_filed: int,
    ) -> AdminUserRead:
        def count(status: DeliveryStatus) -> int:
            return stats.get(status, (0, 0.0))[0]

        completed = count(DeliveryStatus.DELIVERED)
        cancelled = count(DeliveryStatus.CANCELLED)
        active = sum(count(s) for s in ACTIVE_STATUSES)
        # Rate over *finished* orders only: counting the ones still in flight
        # would make every account look better the busier it happens to be today.
        finished = completed + cancelled
        return AdminUserRead(
            user_id=user.id,
            name=user.name,
            phone=user.phone,
            avatar_initial=user.avatar_initial,
            joined_at=user.created_at,
            is_banned=user.is_banned,
            ban_reason=user.ban_reason,
            banned_at=user.banned_at,
            terms_accepted_version=user.terms_accepted_version,
            total_orders=sum(c for c, _ in stats.values()),
            completed_orders=completed,
            cancelled_orders=cancelled,
            active_orders=active,
            total_spend=round(stats.get(DeliveryStatus.DELIVERED, (0, 0.0))[1], 2),
            cancellation_rate=round(cancelled / finished, 3) if finished else 0.0,
            last_order_at=last_order_at,
            disputes_filed=disputes_filed,
        )

    @staticmethod
    def _user_order(delivery: Delivery, rider: User | None) -> AdminUserOrder:
        return AdminUserOrder(
            id=delivery.id,
            status=delivery.status,
            pickup_address=delivery.pickup_address,
            dropoff_address=delivery.dropoff_address,
            total_fare=round(delivery.total_fare, 2),
            payment_method=delivery.payment_method,
            payment_status=delivery.payment_status,
            rider_name=rider.name if rider else None,
            rating=delivery.rating,
            created_at=delivery.created_at,
        )

    @staticmethod
    def _user_payment_method(method: SavedPaymentMethod) -> AdminUserPaymentMethod:
        return AdminUserPaymentMethod(
            id=method.id,
            provider=method.provider,
            account_name=method.account_name,
            masked_phone=_mask_phone(method.phone),
            is_default=method.is_default,
            created_at=method.created_at,
        )

    @staticmethod
    def _user_device(device: DeviceToken) -> AdminUserDevice:
        return AdminUserDevice(
            platform=device.platform,
            token_hint=device.token[:8] + "…",
            created_at=device.created_at,
        )
