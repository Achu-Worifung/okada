"""The message a recipient gets, and whose name is on it.

Every recipient — the final drop and each waypoint — gets a live tracking link
when a rider is assigned, and the handover PIN rides along in the same message
where the sender chose OTP.

These were unit tests with ``repository=None``, asserting only that a link and a
PIN were present. They passed for years while every one of those messages read
*"Your **OkadaDrop** delivery is on the way"* — our name, texted to the customer
of our customer's customer, on a product sold as white-label. So they now run
against a real session and a real fleet, because the fleet's name is the thing
most worth asserting and the old shape could not see it.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.tenancy import DEFAULT_TENANT_ID, current_tenant_id
from app.modules.deliveries.proof import DeliveryProofService
from app.modules.enums import VerificationMethod
from app.modules.tenants.models import Tenant
from app.modules.tenants.repository import TenantRepository


class _RecordingSms:
    """Captures every message instead of sending it."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def send(self, phone: str, message: str) -> None:
        self.sent.append((phone, message))


def _delivery(
    method: VerificationMethod, *, code: str | None, stops=()
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        recipient_phone="+233209876543",
        verification_code=code,
        verification_method=method,
        stops=list(stops),
    )


async def _brand(
    sessionmaker: async_sessionmaker[AsyncSession], **fields: str
) -> None:
    async with sessionmaker() as session:
        tenant = await TenantRepository(session).get(DEFAULT_TENANT_ID)
        for key, value in fields.items():
            setattr(tenant, key, value)
        await session.commit()


async def _notify(
    sessionmaker: async_sessionmaker[AsyncSession], delivery, **overrides
) -> _RecordingSms:
    """Send the notification through a real session, as production does."""
    sms = _RecordingSms()
    settings = get_settings().model_copy(update=overrides)
    async with sessionmaker() as session:
        service = DeliveryProofService(
            repository=SimpleNamespace(session=session),
            sms_sender=sms,
            settings=settings,
        )
        await service.notify_recipients(delivery)
    return sms


async def test_the_message_names_the_fleet_and_never_us(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The one that matters.

    A recipient in Accra is the customer of the fleet's customer. Our name on
    their phone is a broken white-label promise and, per risk A9, evidence that
    we are the carrier — which is the entire thing this pivot exists to stop
    being true.
    """
    await _brand(sessionmaker, app_display_name="Acme Couriers")
    sms = await _notify(sessionmaker, _delivery(VerificationMethod.NONE, code=None))

    _, message = sms.sent[0]
    assert "Acme Couriers" in message
    assert "OkadaDrop" not in message


async def test_the_link_is_on_the_fleets_own_host(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    await _brand(sessionmaker, slug="acme", app_display_name="Acme Couriers")
    sms = await _notify(
        sessionmaker,
        _delivery(VerificationMethod.NONE, code=None),
        console_base_domain="fleetos.app",
    )

    _, message = sms.sent[0]
    assert "https://acme.fleetos.app/track/" in message


async def test_two_fleets_get_two_different_messages(
    sessionmaker: async_sessionmaker[AsyncSession], rival_tenant: uuid.UUID
) -> None:
    """The assertion above cannot pass by accident if the other fleet differs.

    A single global ``web_base_url`` and a hard-coded name would satisfy either
    test alone; only running both fleets in one process shows it is gone.
    """
    await _brand(sessionmaker, slug="acme", app_display_name="Acme Couriers")
    async with sessionmaker() as session:
        rival = await session.get(Tenant, rival_tenant)
        rival.slug, rival.app_display_name = "beta", "Beta Logistics"
        await session.commit()

    ours = await _notify(
        sessionmaker,
        _delivery(VerificationMethod.NONE, code=None),
        console_base_domain="fleetos.app",
    )
    token = current_tenant_id.set(rival_tenant)
    try:
        theirs = await _notify(
            sessionmaker,
            _delivery(VerificationMethod.NONE, code=None),
            console_base_domain="fleetos.app",
        )
    finally:
        current_tenant_id.reset(token)

    assert "Acme Couriers" in ours.sent[0][1]
    assert "acme.fleetos.app" in ours.sent[0][1]
    assert "Beta Logistics" in theirs.sent[0][1]
    assert "beta.fleetos.app" in theirs.sent[0][1]


async def test_without_a_base_domain_the_old_link_shape_still_works(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A tracking SMS is read days after it is sent.

    Breaking every link already sitting in somebody's messages, to fix a
    branding problem, would trade a cosmetic fault for a real one — so with no
    base domain configured the single-domain link is what goes out.
    """
    sms = await _notify(
        sessionmaker,
        _delivery(VerificationMethod.NONE, code=None),
        console_base_domain="",
        web_base_url="https://okadadrop.com/",
    )

    _, message = sms.sent[0]
    # And the trailing slash is normalised — no double slash.
    assert "https://okadadrop.com/track/" in message


async def test_the_handover_pin_rides_along(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    sms = await _notify(sessionmaker, _delivery(VerificationMethod.OTP, code="4821"))
    phone, message = sms.sent[0]
    assert phone == "+233209876543"
    assert "4821" in message
    assert "PIN" in message


async def test_a_delivery_without_otp_carries_no_pin(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    sms = await _notify(sessionmaker, _delivery(VerificationMethod.NONE, code=None))
    assert "PIN" not in sms.sent[0][1]


async def test_every_stop_recipient_is_notified(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    stops = [
        SimpleNamespace(recipient_phone="+233200000001", verification_code="1111"),
        SimpleNamespace(recipient_phone="+233200000002", verification_code="2222"),
    ]
    sms = await _notify(
        sessionmaker, _delivery(VerificationMethod.OTP, code="9999", stops=stops)
    )

    # Final drop + two waypoints — each their own message with their own PIN.
    assert [phone for phone, _ in sms.sent] == [
        "+233209876543",
        "+233200000001",
        "+233200000002",
    ]
    assert "9999" in sms.sent[0][1]
    assert "1111" in sms.sent[1][1]
    assert "2222" in sms.sent[2][1]


@pytest.mark.parametrize("sender", [None])
async def test_no_sms_sender_is_a_noop(sender: None) -> None:
    """Must not raise where SMS is not configured — and must not reach for a
    session either, since the early return happens first."""
    service = DeliveryProofService(repository=None, sms_sender=sender)
    await service.notify_recipients(_delivery(VerificationMethod.OTP, code="1234"))


def test_no_recipient_facing_default_names_us() -> None:
    """The rule, asserted on the defaults rather than one message at a time.

    Three separate strings put our name in front of a fleet's customer, and
    each was found separately: the SMS body, the sender line every text goes
    out under, and the login code a rider gets from their fleet's own
    white-labelled app. They are one rule — *nothing a recipient or a rider
    sees names us* — and the way to stop finding the fourth one by accident is
    to assert the rule where the defaults live.

    Emails are excluded deliberately and are not an oversight: they go to fleet
    *operators*, who are our customers, signed our contract, and know exactly
    who we are.
    """
    from app.core.config import get_settings
    from app.providers.sms.arkesel import ArkeselSmsVerifier

    settings = get_settings()
    ours = "okadadrop"

    assert ours not in settings.arkesel_sender_id.lower(), (
        "the shared sender ID is the name on every text a fleet sends until "
        "their own is approved — about four weeks of somebody else's brand"
    )

    default_login_message = (
        ArkeselSmsVerifier.__init__.__kwdefaults__["message"]
        if ArkeselSmsVerifier.__init__.__kwdefaults__
        else ""
    )
    assert ours not in default_login_message.lower()
    assert "{app}" not in default_login_message, (
        "an app-name slot with our name behind it is how this got here"
    )
