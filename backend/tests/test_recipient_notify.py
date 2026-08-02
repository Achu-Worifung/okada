"""The recipient notification sent when a rider is assigned.

Every recipient — the final drop and each waypoint — gets a live tracking link,
and the handover PIN rides along in the same message when the sender chose OTP.
These are unit tests against the proof service, so no DB or HTTP is involved.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

from app.modules.deliveries.proof import DeliveryProofService
from app.modules.enums import VerificationMethod


class _RecordingSms:
    """Captures every message instead of sending it."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def send(self, phone: str, message: str) -> None:
        self.sent.append((phone, message))


def _delivery(method: VerificationMethod, *, code: str | None, stops=()) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        recipient_phone="+233209876543",
        verification_code=code,
        verification_method=method,
        stops=list(stops),
    )


async def test_otp_recipient_gets_link_and_pin() -> None:
    sms = _RecordingSms()
    service = DeliveryProofService(
        repository=None, sms_sender=sms, web_base_url="https://okadadrop.com"
    )
    delivery = _delivery(VerificationMethod.OTP, code="4821")

    await service.notify_recipients(delivery)

    assert len(sms.sent) == 1
    phone, message = sms.sent[0]
    assert phone == "+233209876543"
    assert f"/track?id={delivery.id}" in message
    assert "4821" in message


async def test_non_otp_recipient_gets_link_without_pin() -> None:
    sms = _RecordingSms()
    service = DeliveryProofService(
        repository=None, sms_sender=sms, web_base_url="https://okadadrop.com/"
    )
    delivery = _delivery(VerificationMethod.NONE, code=None)

    await service.notify_recipients(delivery)

    _, message = sms.sent[0]
    # The trailing slash on the base URL is normalised — no double slash.
    assert f"https://okadadrop.com/track?id={delivery.id}" in message
    assert "PIN" not in message


async def test_every_stop_recipient_is_notified() -> None:
    sms = _RecordingSms()
    service = DeliveryProofService(repository=None, sms_sender=sms)
    stops = [
        SimpleNamespace(recipient_phone="+233200000001", verification_code="1111"),
        SimpleNamespace(recipient_phone="+233200000002", verification_code="2222"),
    ]
    delivery = _delivery(VerificationMethod.OTP, code="9999", stops=stops)

    await service.notify_recipients(delivery)

    # Final drop + two waypoints — each their own message with their own PIN.
    assert [phone for phone, _ in sms.sent] == [
        "+233209876543",
        "+233200000001",
        "+233200000002",
    ]
    assert "9999" in sms.sent[0][1]
    assert "1111" in sms.sent[1][1]
    assert "2222" in sms.sent[2][1]


async def test_no_sms_sender_is_a_noop() -> None:
    service = DeliveryProofService(repository=None, sms_sender=None)
    # Must not raise when SMS is not configured (dev/tests without Twilio).
    await service.notify_recipients(_delivery(VerificationMethod.OTP, code="1234"))
