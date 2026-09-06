"""The console's actions: the board, the socket, and what a dispatcher does.

Reading was the easy half. This is where the console starts *changing* things —
moving a job between riders, creating jobs in bulk, ending someone's access —
and where the ways to be wrong stop being cosmetic. The tests are weighted at
that: the transition that a rider must not be able to drive, the ticket that
must only work once, the removal that must take effect now rather than next week.
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.dispatch.offer_store import OfferStore, _tried_key
from app.modules.enums import DeliveryStatus, FleetRole, UserRole
from app.modules.fleet.models import FleetUser
from app.modules.riders.location_store import RiderLocationStore
from app.modules.riders.models import Rider, RiderShift
from app.modules.users.models import User
from tests.conftest import TEST_PHONE

PICKUP_LAT, PICKUP_LNG = 5.5560, -0.1820

_SIGNUP = {
    "email": "owner@acme.gh",
    "password": "hunter2hunter2",
    "company": "Acme Couriers",
}

_JOB = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": PICKUP_LAT,
    "pickup_lng": PICKUP_LNG,
    "dropoff_address": "East Legon — A&C Mall, Accra",
    "dropoff_lat": 5.6360,
    "dropoff_lng": -0.1530,
    "package_size": "small",
    "recipient_name": "Ama Mensah",
    "recipient_phone": "+233209876543",
    "payment_method": "cash",
}


async def console(client: AsyncClient, **overrides: str) -> dict[str, str]:
    """Sign a fleet owner in and return their console headers."""
    response = await client.post(
        "/api/v1/fleet/register", json={**_SIGNUP, **overrides}
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def _rider(
    sessionmaker: async_sessionmaker[AsyncSession], phone: str = "+233201110001"
) -> uuid.UUID:
    """A rider on the founding fleet's roster."""
    async with sessionmaker() as session:
        user = User(phone=phone, name="Kofi Mensah", role=UserRole.RIDER)
        session.add(user)
        await session.flush()
        session.add(Rider(user_id=user.id, vehicle="Honda ACE", is_online=True))
        await session.commit()
        return user.id


async def _job(client: AsyncClient, headers: dict[str, str]) -> str:
    response = await client.post("/api/v1/fleet/jobs", json=_JOB, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["delivery"]["id"]


# -- creating and assigning -------------------------------------------------


async def test_a_dispatcher_can_book_a_job_the_fleet_took_by_phone(
    client: AsyncClient
) -> None:
    headers = await console(client)
    body = (
        await client.post("/api/v1/fleet/jobs", json=_JOB, headers=headers)
    ).json()
    delivery = body["delivery"]
    assert delivery["status"] == DeliveryStatus.PENDING
    assert delivery["recipient_name"] == "Ama Mensah"
    assert body["rider_unavailable_reason"] is None

    listed = await client.get("/api/v1/fleet/jobs", headers=headers)
    assert [j["id"] for j in listed.json()["items"]] == [delivery["id"]]


# -- naming a rider while booking --------------------------------------------
# A dispatcher who already knows who should take a job can skip the pool
# entirely — but the picker they chose from can go stale in the gap between
# loading it and this request landing, so every reason a rider can fall out of
# it needs the same answer: the job still books, just without them.


async def _skip_verification(client: AsyncClient, headers: dict[str, str]) -> None:
    """Rider verification is enforced by default, and these tests are about
    presence and availability, not documents — so turn it off, the same
    owner-only lever the console itself exposes at Settings."""
    response = await client.patch(
        "/api/v1/fleet/settings",
        json={"require_rider_verification": False},
        headers=headers,
    )
    assert response.status_code == 200, response.text


async def _online(fake_redis, rider_id: uuid.UUID) -> None:
    from app.core.config import get_settings

    settings = get_settings()
    await RiderLocationStore(
        fake_redis,
        presence_ttl_s=settings.rider_presence_ttl_s,
        available_ttl_s=settings.rider_available_ttl_s,
    ).heartbeat(rider_id, PICKUP_LAT, PICKUP_LNG)


async def test_booking_with_a_rider_hands_it_straight_to_them(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession], fake_redis
) -> None:
    headers = await console(client)
    await _skip_verification(client, headers)
    rider_id = await _rider(sessionmaker)
    await _online(fake_redis, rider_id)

    response = await client.post(
        "/api/v1/fleet/jobs",
        json={**_JOB, "rider_id": str(rider_id)},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["rider_unavailable_reason"] is None
    assert body["delivery"]["status"] == DeliveryStatus.ACCEPTED
    assert body["delivery"]["rider_id"] == str(rider_id)


async def test_booking_with_a_rider_already_on_a_job_leaves_it_pending(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession], fake_redis
) -> None:
    headers = await console(client)
    await _skip_verification(client, headers)
    rider_id = await _rider(sessionmaker)
    await _online(fake_redis, rider_id)

    earlier = await _job(client, headers)
    await client.post(
        f"/api/v1/fleet/jobs/{earlier}/assign",
        json={"rider_id": str(rider_id)},
        headers=headers,
    )

    response = await client.post(
        "/api/v1/fleet/jobs",
        json={**_JOB, "rider_id": str(rider_id)},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["delivery"]["status"] == DeliveryStatus.PENDING
    assert body["delivery"]["rider_id"] is None
    assert "another job" in body["rider_unavailable_reason"]


async def test_booking_with_an_offline_rider_leaves_it_pending(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """No heartbeat at all — the rider named never came online, or went
    offline in the gap between the picker loading and this request landing."""
    headers = await console(client)
    await _skip_verification(client, headers)
    rider_id = await _rider(sessionmaker)

    response = await client.post(
        "/api/v1/fleet/jobs",
        json={**_JOB, "rider_id": str(rider_id)},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["delivery"]["status"] == DeliveryStatus.PENDING
    assert "offline" in body["rider_unavailable_reason"]


async def test_booking_with_an_unknown_rider_leaves_it_pending(
    client: AsyncClient,
) -> None:
    headers = await console(client)
    response = await client.post(
        "/api/v1/fleet/jobs",
        json={**_JOB, "rider_id": str(uuid.uuid4())},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["delivery"]["status"] == DeliveryStatus.PENDING
    assert "no longer exists" in body["rider_unavailable_reason"]


async def test_assigning_puts_the_job_on_a_named_rider(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    headers = await console(client)
    job_id = await _job(client, headers)
    rider_id = await _rider(sessionmaker)

    assigned = await client.post(
        f"/api/v1/fleet/jobs/{job_id}/assign",
        json={"rider_id": str(rider_id)},
        headers=headers,
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["status"] == DeliveryStatus.ACCEPTED
    assert assigned.json()["rider_id"] == str(rider_id)


async def test_assigning_clears_an_offer_the_dispatch_loop_had_in_flight(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    fake_redis,
) -> None:
    """Otherwise the loop can land a second acceptance on a job placed by hand.

    The dispatcher and the dispatch loop are two writers on one job, and the
    console is the one that has a human behind it.
    """
    headers = await console(client)
    job_id = await _job(client, headers)
    rider_id = await _rider(sessionmaker)
    other_rider = uuid.uuid4()

    offers = OfferStore(fake_redis, state_ttl_s=240)
    await offers.create_offer(uuid.UUID(job_id), other_rider, ttl_s=60)
    assert await offers.get_offer(uuid.UUID(job_id)) == other_rider

    await client.post(
        f"/api/v1/fleet/jobs/{job_id}/assign",
        json={"rider_id": str(rider_id)},
        headers=headers,
    )
    assert await offers.get_offer(uuid.UUID(job_id)) is None
    # And the loop's own claim now finds nothing to claim.
    assert await offers.claim_offer(uuid.UUID(job_id), other_rider) is False


# -- redispatch -------------------------------------------------------------


async def test_redispatch_works_on_a_job_nobody_took(
    client: AsyncClient, fake_redis
) -> None:
    """The case the exceptions strip is mostly made of.

    A job everyone nearby declined sits in PENDING with a tried-set naming all
    of them, and the next sweep starts from "no one is left". Redispatch was an
    alias for unassign, which requires a rider — so the console's only remedy
    for its largest exception bucket refused to run on it.
    """
    headers = await console(client)
    job_id = await _job(client, headers)

    offers = OfferStore(fake_redis, state_ttl_s=240)
    await offers.add_tried(uuid.UUID(job_id), uuid.uuid4())
    await offers.add_tried(uuid.UUID(job_id), uuid.uuid4())

    again = await client.post(
        f"/api/v1/fleet/jobs/{job_id}/redispatch", headers=headers
    )
    assert again.status_code == 200, again.text
    assert again.json()["status"] == DeliveryStatus.PENDING
    assert await offers.get_tried(uuid.UUID(job_id)) == set(), (
        "the whole point: the riders who already refused are forgotten"
    )
    # No transition, so no invented event — the job did not change state, it
    # was simply announced again.
    assert [e["status"] for e in again.json()["events"]] == [
        DeliveryStatus.PENDING
    ]


async def test_redispatching_an_accepted_job_takes_it_off_its_rider(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    headers = await console(client)
    job_id = await _job(client, headers)
    rider_id = await _rider(sessionmaker)
    await client.post(
        f"/api/v1/fleet/jobs/{job_id}/assign",
        json={"rider_id": str(rider_id)},
        headers=headers,
    )

    again = await client.post(
        f"/api/v1/fleet/jobs/{job_id}/redispatch", headers=headers
    )
    assert again.status_code == 200, again.text
    body = again.json()
    assert body["status"] == DeliveryStatus.PENDING
    assert body["rider_id"] is None
    assert body["events"][-1]["note"] == "Redispatched"


async def test_a_finished_job_cannot_be_sent_out_again(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    from app.modules.deliveries.models import Delivery

    headers = await console(client)
    job_id = await _job(client, headers)
    async with sessionmaker() as session:
        delivery = await session.get(Delivery, uuid.UUID(job_id))
        delivery.status = DeliveryStatus.DELIVERED
        await session.commit()

    refused = await client.post(
        f"/api/v1/fleet/jobs/{job_id}/redispatch", headers=headers
    )
    assert refused.status_code == 409, refused.text


# -- cancel -----------------------------------------------------------------


async def test_a_dispatcher_can_cancel_a_job_they_did_not_book(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The reason this is not ``DeliveryService.cancel``.

    That one is scoped to the sender who booked, which answers "the customer
    changed their mind". A dispatcher acts for the *fleet*, so a job that
    arrived through the rider app or a partner key — most of them — has to be
    cancellable too, and under the sender-scoped call it simply would not be.
    """
    from app.modules.deliveries.models import Delivery

    headers = await console(client)
    job_id = await _job(client, headers)
    # Re-owned to somebody who is not the console's service account, which is
    # exactly the case the sender-scoped cancel refuses.
    async with sessionmaker() as session:
        stranger = User(phone="+233207654321", name="Someone Else")
        session.add(stranger)
        await session.flush()
        delivery = await session.get(Delivery, uuid.UUID(job_id))
        delivery.sender_id = stranger.id
        await session.commit()

    cancelled = await client.post(
        f"/api/v1/fleet/jobs/{job_id}/cancel", headers=headers
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == DeliveryStatus.CANCELLED


async def test_cancelling_clears_a_live_offer(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    fake_redis,
) -> None:
    """An offer that outlives its job is a rider accepting a delivery that is
    already dead — an accepted job that vanishes from their screen, and a
    recipient who never hears anything at all."""
    headers = await console(client)
    job_id = await _job(client, headers)
    rider_id = await _rider(sessionmaker)

    offers = OfferStore(fake_redis, state_ttl_s=240)
    await offers.create_offer(uuid.UUID(job_id), rider_id, ttl_s=60)
    assert await offers.get_offer(uuid.UUID(job_id)) == rider_id

    await client.post(f"/api/v1/fleet/jobs/{job_id}/cancel", headers=headers)
    assert await offers.get_offer(uuid.UUID(job_id)) is None
    assert await offers.claim_offer(uuid.UUID(job_id), rider_id) is False


async def test_cancelling_tells_the_assigned_rider(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    from app.modules.tracking.broadcaster import get_broadcaster, rider_channel

    headers = await console(client)
    job_id = await _job(client, headers)
    rider_id = await _rider(sessionmaker)
    await client.post(
        f"/api/v1/fleet/jobs/{job_id}/assign",
        json={"rider_id": str(rider_id)},
        headers=headers,
    )

    broadcaster = get_broadcaster()
    async with broadcaster.subscribe_channel(rider_channel(rider_id)) as queue:
        await client.post(f"/api/v1/fleet/jobs/{job_id}/cancel", headers=headers)
        event = queue.get_nowait()
    assert event == {"type": "cancel", "delivery_id": job_id}


async def test_a_job_in_transit_cannot_be_cancelled(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The rider is on the final leg with the parcel in their bag.

    Enforced by DELIVERY_TRANSITIONS rather than by a status list written out
    again in the console — a second copy of the rule is a second thing to keep
    in step, and this is the case where being out of step strands a real
    package.
    """
    from app.modules.deliveries.models import Delivery

    headers = await console(client)
    job_id = await _job(client, headers)
    async with sessionmaker() as session:
        delivery = await session.get(Delivery, uuid.UUID(job_id))
        delivery.status = DeliveryStatus.IN_TRANSIT
        await session.commit()

    refused = await client.post(
        f"/api/v1/fleet/jobs/{job_id}/cancel", headers=headers
    )
    assert refused.status_code == 409, refused.text


# -- unassign ---------------------------------------------------------------


async def test_unassigning_returns_the_job_to_the_pool_intact(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The whole reason this is not a cancel.

    The recipient is holding a tracking link. Cancelling and re-booking hands
    them a reference they have never seen, for a package that is still coming.
    """
    headers = await console(client)
    job_id = await _job(client, headers)
    rider_id = await _rider(sessionmaker)
    await client.post(
        f"/api/v1/fleet/jobs/{job_id}/assign",
        json={"rider_id": str(rider_id)},
        headers=headers,
    )

    unassigned = await client.post(
        f"/api/v1/fleet/jobs/{job_id}/unassign", headers=headers
    )
    assert unassigned.status_code == 200, unassigned.text
    body = unassigned.json()
    assert body["id"] == job_id, "the job keeps its identity"
    assert body["status"] == DeliveryStatus.PENDING
    assert body["rider_id"] is None
    # The history is still there, with the unassign written into it.
    statuses = [e["status"] for e in body["events"]]
    assert statuses == [
        DeliveryStatus.PENDING,
        DeliveryStatus.ACCEPTED,
        DeliveryStatus.PENDING,
    ]

    # And the tracking link the recipient holds still resolves.
    tracked = await client.get(f"/api/v1/track/{job_id}/public")
    assert tracked.status_code == 200, tracked.text


async def test_unassigning_forgets_who_has_already_refused(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    fake_redis,
) -> None:
    """Without this the re-dispatch starts from "everyone nearby said no" and
    the job sits in PENDING until it expires — which looks exactly like the
    dispatch pipeline being broken."""
    headers = await console(client)
    job_id = await _job(client, headers)
    rider_id = await _rider(sessionmaker)
    await client.post(
        f"/api/v1/fleet/jobs/{job_id}/assign",
        json={"rider_id": str(rider_id)},
        headers=headers,
    )

    offers = OfferStore(fake_redis, state_ttl_s=240)
    await offers.add_tried(uuid.UUID(job_id), uuid.uuid4())
    await offers.add_tried(uuid.UUID(job_id), uuid.uuid4())
    assert len(await offers.get_tried(uuid.UUID(job_id))) == 2

    await client.post(f"/api/v1/fleet/jobs/{job_id}/unassign", headers=headers)
    assert await offers.get_tried(uuid.UUID(job_id)) == set()
    assert not await fake_redis.exists(_tried_key(uuid.UUID(job_id)))


async def test_unassigning_tells_the_rider_their_job_is_over(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The rider is not on the sender's tracking channel, so without this their
    job screen waits forever on work that is no longer theirs."""
    from app.modules.tracking.broadcaster import get_broadcaster, rider_channel

    headers = await console(client)
    job_id = await _job(client, headers)
    rider_id = await _rider(sessionmaker)
    await client.post(
        f"/api/v1/fleet/jobs/{job_id}/assign",
        json={"rider_id": str(rider_id)},
        headers=headers,
    )

    broadcaster = get_broadcaster()
    async with broadcaster.subscribe_channel(rider_channel(rider_id)) as queue:
        await client.post(f"/api/v1/fleet/jobs/{job_id}/unassign", headers=headers)
        event = queue.get_nowait()
    assert event == {"type": "cancel", "delivery_id": job_id}


async def test_a_rider_cannot_hand_a_job_back_themselves(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    auth_headers: dict[str, str],
) -> None:
    """The guard that keeps the widened transition table from being a hole.

    ``ACCEPTED → PENDING`` exists for the dispatcher and for nobody else. A
    rider who could drive it would be returning the jobs they liked least while
    keeping the acceptance they were credited for.
    """
    headers = await console(client)
    job_id = await _job(client, headers)

    # The rider is the account behind ``auth_headers``.
    async with sessionmaker() as session:
        user = (
            await session.execute(select(User).where(User.phone == TEST_PHONE))
        ).scalar_one()
        user.role = UserRole.RIDER
        session.add(Rider(user_id=user.id, is_online=True))
        await session.commit()
        rider_id = user.id

    await client.post(
        f"/api/v1/fleet/jobs/{job_id}/assign",
        json={"rider_id": str(rider_id)},
        headers=headers,
    )

    refused = await client.post(
        f"/api/v1/riders/deliveries/{job_id}/status",
        json={"status": "pending"},
        headers=auth_headers,
    )
    assert refused.status_code == 403, refused.text


async def test_unassigning_a_job_nobody_has_accepted_is_refused(
    client: AsyncClient
) -> None:
    headers = await console(client)
    job_id = await _job(client, headers)
    refused = await client.post(
        f"/api/v1/fleet/jobs/{job_id}/unassign", headers=headers
    )
    assert refused.status_code == 409, refused.text


async def test_a_viewer_cannot_move_jobs_around(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    headers = await console(client)
    job_id = await _job(client, headers)
    async with sessionmaker() as session:
        account = (await session.execute(select(FleetUser))).scalar_one()
        account.role = FleetRole.VIEWER
        await session.commit()

    refused = await client.post(
        f"/api/v1/fleet/jobs/{job_id}/unassign", headers=headers
    )
    assert refused.status_code == 403, refused.text


# -- the board --------------------------------------------------------------


async def test_the_board_shows_online_riders_and_open_jobs(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    fake_redis,
) -> None:
    from app.core.config import get_settings

    headers = await console(client)
    job_id = await _job(client, headers)
    rider_id = await _rider(sessionmaker)

    settings = get_settings()
    store = RiderLocationStore(
        fake_redis,
        presence_ttl_s=settings.rider_presence_ttl_s,
        available_ttl_s=settings.rider_available_ttl_s,
    )
    await store.heartbeat(rider_id, PICKUP_LAT, PICKUP_LNG)

    board = await client.get("/api/v1/fleet/board", headers=headers)
    assert board.status_code == 200, board.text
    body = board.json()
    assert body["live_positions"] is True
    assert [j["id"] for j in body["jobs"]] == [job_id]
    assert len(body["riders"]) == 1
    dot = body["riders"][0]
    assert dot["user_id"] == str(rider_id)
    assert dot["vehicle"] == "Honda ACE"
    assert dot["delivery_id"] is None, "an idle rider is the dispatchable one"
    assert abs(dot["lat"] - PICKUP_LAT) < 0.001


async def test_the_board_names_the_job_a_rider_is_carrying(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    fake_redis,
) -> None:
    from app.core.config import get_settings

    headers = await console(client)
    job_id = await _job(client, headers)
    rider_id = await _rider(sessionmaker)
    await client.post(
        f"/api/v1/fleet/jobs/{job_id}/assign",
        json={"rider_id": str(rider_id)},
        headers=headers,
    )

    settings = get_settings()
    await RiderLocationStore(
        fake_redis,
        presence_ttl_s=settings.rider_presence_ttl_s,
        available_ttl_s=settings.rider_available_ttl_s,
    ).heartbeat(rider_id, PICKUP_LAT, PICKUP_LNG)

    body = (await client.get("/api/v1/fleet/board", headers=headers)).json()
    assert body["riders"][0]["delivery_id"] == job_id


async def test_a_rider_who_stopped_heartbeating_is_not_a_dot(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    fake_redis,
) -> None:
    """A ten-minute-old fix drawn as current is a worse answer than no dot."""
    from app.core.config import get_settings
    from app.modules.riders.location_store import _presence_key

    headers = await console(client)
    rider_id = await _rider(sessionmaker)
    settings = get_settings()
    store = RiderLocationStore(
        fake_redis,
        presence_ttl_s=settings.rider_presence_ttl_s,
        available_ttl_s=settings.rider_available_ttl_s,
    )
    await store.heartbeat(rider_id, PICKUP_LAT, PICKUP_LNG)
    await fake_redis.delete(_presence_key(rider_id))  # the heartbeat stopped

    body = (await client.get("/api/v1/fleet/board", headers=headers)).json()
    assert body["riders"] == []


# -- the socket ticket ------------------------------------------------------


async def test_a_ticket_is_single_use_and_names_its_own_fleet(
    client: AsyncClient, fake_redis, rival_tenant: uuid.UUID
) -> None:
    """Two connections racing one ticket must not both be let in, and a ticket
    minted by one fleet must not be addressable by another."""
    from app.modules.fleet.sessions import _encode_tenant
    from app.modules.fleet.ws_tickets import WsTicketStore

    headers = await console(client)
    minted = await client.post("/api/v1/fleet/ws-ticket", headers=headers)
    assert minted.status_code == 201, minted.text
    assert minted.json()["expires_in_s"] == 60
    ticket = minted.json()["ticket"]
    assert ticket.startswith("ft_")

    store = WsTicketStore(fake_redis)

    # Bind a different fleet first. A WebSocket handshake arrives with no tenant
    # bound at all, and this is the closest a test can get to that: if the
    # ticket did not carry its own fleet, this lookup would go to the wrong
    # namespace and find nothing — which is how the bug would present, as some
    # customers' boards simply never connecting.
    from app.core.tenancy import current_tenant_id

    elsewhere = current_tenant_id.set(rival_tenant)
    try:
        assert await store.spend(ticket) is not None
        assert await store.spend(ticket) is None, "single use"
    finally:
        current_tenant_id.reset(elsewhere)

    # Re-point a fresh ticket at the rival fleet: it finds nothing, because the
    # tenant segment narrows the search rather than widening it.
    second = (
        await client.post("/api/v1/fleet/ws-ticket", headers=headers)
    ).json()["ticket"]
    _, _, random_half = second.split("_", 2)
    forged = f"ft_{_encode_tenant(rival_tenant)}_{random_half}"
    assert await store.spend(forged) is None


async def test_a_ticket_that_is_not_ours_opens_nothing(
    client: AsyncClient, fake_redis
) -> None:
    from app.modules.fleet.ws_tickets import WsTicketStore

    store = WsTicketStore(fake_redis)
    for junk in ("", "nonsense", "ft_", "ft_zzzz_abc", "fs_aaaa_bbb"):
        assert await store.spend(junk) is None


async def test_the_fleet_channel_carries_job_events_to_the_board(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """Mirrored from ``_append_event`` so a transition added later reaches the
    board by construction rather than by somebody remembering."""
    from app.core.tenancy import DEFAULT_TENANT_ID, current_tenant_id
    from app.modules.tracking.broadcaster import fleet_channel, get_broadcaster

    headers = await console(client)
    rider_id = await _rider(sessionmaker)

    token = current_tenant_id.set(DEFAULT_TENANT_ID)
    try:
        channel = fleet_channel()
    finally:
        current_tenant_id.reset(token)

    broadcaster = get_broadcaster()
    async with broadcaster.subscribe_channel(channel) as queue:
        job_id = await _job(client, headers)
        await client.post(
            f"/api/v1/fleet/jobs/{job_id}/assign",
            json={"rider_id": str(rider_id)},
            headers=headers,
        )
        events = []
        while not queue.empty():
            events.append(queue.get_nowait())

    statuses = [e["status"] for e in events if e["type"] == "event"]
    assert statuses == [DeliveryStatus.PENDING, DeliveryStatus.ACCEPTED]
    assert events[-1]["rider_id"] == str(rider_id)


# -- CSV import -------------------------------------------------------------

_CSV_HEADER = (
    "pickup_address,pickup_lat,pickup_lng,dropoff_address,dropoff_lat,"
    "dropoff_lng,recipient_name,recipient_phone"
)
_GOOD_ROW = (
    "Osu Oxford Street,5.5560,-0.1820,East Legon A&C Mall,5.6360,-0.1530,"
    "Ama Mensah,+233209876543"
)


async def test_a_csv_creates_every_job_in_it(client: AsyncClient) -> None:
    headers = await console(client)
    content = "\n".join([_CSV_HEADER, _GOOD_ROW, _GOOD_ROW, _GOOD_ROW])
    response = await client.post(
        "/api/v1/fleet/jobs/import", json={"content": content}, headers=headers
    )
    assert response.status_code == 201, response.text
    assert response.json()["created"] == 3
    listed = await client.get("/api/v1/fleet/jobs", headers=headers)
    assert listed.json()["total"] == 3


async def test_one_bad_row_imports_nothing_and_says_which(
    client: AsyncClient
) -> None:
    """A half-import cannot be recovered from safely: the dispatcher cannot tell
    which half went in, and booking twice sends a real rider to collect a
    package that is already gone."""
    headers = await console(client)
    bad = _GOOD_ROW.replace("5.5560", "over there")
    content = "\n".join([_CSV_HEADER, _GOOD_ROW, bad, _GOOD_ROW])

    response = await client.post(
        "/api/v1/fleet/jobs/import", json={"content": content}, headers=headers
    )
    assert response.status_code == 422, response.text
    errors = response.json()["error"]["details"]["errors"]
    assert [e["row"] for e in errors] == [3], "row 1 is the header, so the bad row is 3"
    assert "over there" in errors[0]["message"]

    listed = await client.get("/api/v1/fleet/jobs", headers=headers)
    assert listed.json()["total"] == 0, "nothing was imported"


async def test_a_csv_missing_a_column_is_refused_before_any_row(
    client: AsyncClient
) -> None:
    headers = await console(client)
    content = "pickup_address,pickup_lat\nOsu,5.5560"
    response = await client.post(
        "/api/v1/fleet/jobs/import", json={"content": content}, headers=headers
    )
    assert response.status_code == 422, response.text
    missing = {e["field"] for e in response.json()["error"]["details"]["errors"]}
    assert "recipient_phone" in missing


# -- exceptions -------------------------------------------------------------


async def test_a_job_nobody_took_shows_up_as_unassigned(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    from app.modules.deliveries.models import Delivery

    headers = await console(client)
    job_id = await _job(client, headers)
    async with sessionmaker() as session:
        delivery = await session.get(Delivery, uuid.UUID(job_id))
        delivery.created_at = datetime.now(UTC) - timedelta(hours=2)
        await session.commit()

    body = (
        await client.get("/api/v1/fleet/jobs/exceptions", headers=headers)
    ).json()
    assert [j["id"] for j in body["unassigned"]] == [job_id]
    assert body["total"] == 1


async def test_a_job_in_both_buckets_is_counted_once(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The buckets overlap on purpose — hiding a job from one because it is in
    the other is how something gets missed — but the badge must not double it."""
    from app.modules.deliveries.models import Delivery

    headers = await console(client)
    job_id = await _job(client, headers)
    async with sessionmaker() as session:
        delivery = await session.get(Delivery, uuid.UUID(job_id))
        delivery.created_at = datetime.now(UTC) - timedelta(hours=2)
        delivery.scheduled_at = datetime.now(UTC) - timedelta(hours=1)
        await session.commit()

    body = (
        await client.get("/api/v1/fleet/jobs/exceptions", headers=headers)
    ).json()
    assert [j["id"] for j in body["unassigned"]] == [job_id]
    assert [j["id"] for j in body["late"]] == [job_id]
    assert body["total"] == 1


def test_scheduled_at_is_timezone_aware() -> None:
    """The "late" bucket compares ``scheduled_at`` with an aware ``now()``, and
    PostgreSQL refuses that against a naive column.

    Asserted on the column type rather than through the endpoint on purpose:
    the test above exercises exactly this comparison and **passes either way**
    on SQLite, which has no timestamp type to disagree about. The bug it could
    not see was a 500 on every real deployment, found by running the endpoint
    against PostgreSQL 16 by hand. This is the cheapest guard that runs in the
    offline suite.
    """
    from app.modules.deliveries.models import Delivery

    assert Delivery.__table__.c.scheduled_at.type.timezone is True


# -- earnings ---------------------------------------------------------------


async def _shift(
    sessionmaker: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID,
    *,
    hours: float,
    earnings: float,
    days_ago: int = 1,
) -> None:
    async with sessionmaker() as session:
        ended = datetime.now(UTC) - timedelta(days=days_ago)
        session.add(
            RiderShift(
                user_id=user_id,
                started_at=ended - timedelta(hours=hours),
                ended_at=ended,
                hourly_rate=earnings / hours,
                earnings=earnings,
            )
        )
        await session.commit()


async def test_earnings_total_a_riders_shifts_in_the_window(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    headers = await console(client)
    rider_id = await _rider(sessionmaker)
    await _shift(sessionmaker, rider_id, hours=5, earnings=50.0)
    await _shift(sessionmaker, rider_id, hours=3, earnings=30.0, days_ago=2)
    # Outside the window, and must not be counted.
    await _shift(sessionmaker, rider_id, hours=8, earnings=80.0, days_ago=60)

    today = date.today()
    response = await client.get(
        "/api/v1/fleet/riders/earnings",
        params={"from": str(today - timedelta(days=7)), "to": str(today)},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    line = next(r for r in body["riders"] if r["user_id"] == str(rider_id))
    assert line["shifts"] == 2
    assert line["hours"] == 8.0
    assert line["shift_earnings"] == 80.0
    assert line["unpaid_earnings"] == 80.0
    assert body["total_unpaid"] == 80.0


async def test_marking_paid_is_idempotent(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """Running it twice must not rewrite the date the fleet actually paid."""
    headers = await console(client)
    rider_id = await _rider(sessionmaker)
    await _shift(sessionmaker, rider_id, hours=5, earnings=50.0)

    today = date.today()
    window = {"from_date": str(today - timedelta(days=7)), "to_date": str(today)}
    first = await client.post(
        f"/api/v1/fleet/riders/{rider_id}/earnings/mark-paid",
        json=window,
        headers=headers,
    )
    assert first.status_code == 200, first.text
    assert first.json()["shifts_marked"] == 1

    async with sessionmaker() as session:
        stamped = (await session.execute(select(RiderShift))).scalar_one().paid_at
    assert stamped is not None

    second = await client.post(
        f"/api/v1/fleet/riders/{rider_id}/earnings/mark-paid",
        json=window,
        headers=headers,
    )
    assert second.json()["shifts_marked"] == 0
    async with sessionmaker() as session:
        assert (await session.execute(select(RiderShift))).scalar_one().paid_at == stamped


async def test_earnings_export_as_csv(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The fleet's accountant works in a spreadsheet, not in our console."""
    headers = await console(client)
    rider_id = await _rider(sessionmaker)
    await _shift(sessionmaker, rider_id, hours=4, earnings=40.0)

    today = date.today()
    response = await client.get(
        "/api/v1/fleet/riders/earnings",
        params={
            "from": str(today - timedelta(days=7)),
            "to": str(today),
            "format": "csv",
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    lines = response.text.strip().splitlines()
    assert lines[0].startswith("rider,phone,shifts,hours")
    assert "+233201110001" in lines[1]
    assert "40.00" in lines[1]


# -- members ----------------------------------------------------------------


async def test_removing_someone_signs_them_out_on_their_next_request(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The case the whole session table exists for.

    A dismissed dispatcher who kept working until their token expired would make
    the opaque-session design decorative.
    """
    owner = await console(client)
    invited = await client.post(
        "/api/v1/fleet/members",
        json={"email": "dispatch@acme.gh", "role": "dispatcher"},
        headers=owner,
    )
    assert invited.status_code == 201, invited.text
    member_id = invited.json()["id"]

    # Give them a real session by setting a password they can sign in with.
    async with sessionmaker() as session:
        from app.modules.fleet.security import hash_password

        account = await session.get(FleetUser, uuid.UUID(member_id))
        account.password_hash = hash_password("hunter2hunter2", iterations=1)
        await session.commit()
    signed_in = await client.post(
        "/api/v1/fleet/login",
        json={"email": "dispatch@acme.gh", "password": "hunter2hunter2"},
    )
    assert signed_in.status_code == 200, signed_in.text
    theirs = {"Authorization": f"Bearer {signed_in.json()['access_token']}"}
    assert (await client.get("/api/v1/fleet/me", headers=theirs)).status_code == 200

    removed = await client.delete(
        f"/api/v1/fleet/members/{member_id}", headers=owner
    )
    assert removed.status_code == 204, removed.text
    assert (await client.get("/api/v1/fleet/me", headers=theirs)).status_code == 401


async def test_demoting_someone_takes_effect_now_not_next_week(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """A demoted owner who kept owner reach until their token expired would not
    really have been demoted.

    Unlike removal — which the database's own ``ON DELETE CASCADE`` would clean
    up anyway — nothing here deletes a row, so re-issuing the session is the
    only thing that makes the new role bite.
    """
    owner = await console(client)
    second = await client.post(
        "/api/v1/fleet/members",
        json={"email": "second@acme.gh", "role": "owner"},
        headers=owner,
    )
    assert second.status_code == 201, second.text

    async with sessionmaker() as session:
        from app.modules.fleet.security import hash_password

        account = await session.get(FleetUser, uuid.UUID(second.json()["id"]))
        account.password_hash = hash_password("hunter2hunter2", iterations=1)
        await session.commit()
    theirs = {
        "Authorization": "Bearer "
        + (
            await client.post(
                "/api/v1/fleet/login",
                json={"email": "second@acme.gh", "password": "hunter2hunter2"},
            )
        ).json()["access_token"]
    }
    # An owner may change the rate card.
    assert (
        await client.patch(
            "/api/v1/fleet/settings",
            json={"pricing_base_fare": 6.0},
            headers=theirs,
        )
    ).status_code == 200

    demoted = await client.patch(
        f"/api/v1/fleet/members/{second.json()['id']}",
        json={"role": "viewer"},
        headers=owner,
    )
    assert demoted.status_code == 200, demoted.text
    # Their session is gone, so the very next request is unauthenticated rather
    # than merely under-privileged.
    assert (
        await client.patch(
            "/api/v1/fleet/settings",
            json={"pricing_base_fare": 7.0},
            headers=theirs,
        )
    ).status_code == 401


async def test_the_last_owner_cannot_leave_the_fleet_locked_out(
    client: AsyncClient
) -> None:
    """Recovering from this needs impersonation — a support ticket and us
    reading their data. Too high a price for a mis-click."""
    owner = await console(client)
    me = (await client.get("/api/v1/fleet/me", headers=owner)).json()

    refused = await client.delete(
        f"/api/v1/fleet/members/{me['id']}", headers=owner
    )
    assert refused.status_code == 409, refused.text

    demoted = await client.patch(
        f"/api/v1/fleet/members/{me['id']}",
        json={"role": "viewer"},
        headers=owner,
    )
    assert demoted.status_code == 403, demoted.text


async def test_only_an_owner_invites(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    headers = await console(client)
    async with sessionmaker() as session:
        account = (await session.execute(select(FleetUser))).scalar_one()
        account.role = FleetRole.DISPATCHER
        await session.commit()

    refused = await client.post(
        "/api/v1/fleet/members",
        json={"email": "someone@acme.gh", "role": "viewer"},
        headers=headers,
    )
    assert refused.status_code == 403, refused.text
