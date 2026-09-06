"""The Arkesel wire format, and telling one failure from another.

Two things are worth testing about a provider client: that it sends what the API
actually expects, and that its failures arrive as something a human can act on.

The second matters more than it looks. "Your credit ran out", "the networks
rejected your brand name" and "your key is wrong" are three different problems
with three different fixes, and a fleet whose recipients stopped getting
tracking links needs to know which one it has. Collapsing them into "SMS failed"
is how a support ticket takes three days.
"""
from __future__ import annotations

import httpx
import pytest

from app.core.exceptions import ProviderError
from app.providers.sms.arkesel import (
    SENDER_ID_MAX,
    ArkeselSmsSender,
    ArkeselSmsVerifier,
)
from app.providers.sms.otp_store import CODE_TTL_S, OtpCodeStore

_OK = {"code": "ok", "message": "Successfully Send", "balance": 17706}


def _code_in(call: dict) -> str:
    """The six digits out of the message we just "sent"."""
    return "".join(c for c in call["json"]["message"] if c.isdigit())[:6]


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """Records every outbound call and replies 200/ok unless told otherwise."""
    calls: list[dict] = []

    async def fake_post(self, url, *, json=None, headers=None, **kwargs):
        calls.append({"url": url, "json": json, "headers": headers})
        return httpx.Response(200, json=_OK, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    return calls


async def test_a_send_matches_the_documented_request(sent: list[dict]) -> None:
    await ArkeselSmsSender("api-key-123", "AcmeGH").send(
        "+233209876543", "Your parcel is on the way."
    )

    assert len(sent) == 1
    call = sent[0]
    assert call["url"] == "https://sms.arkesel.com/api/v2/sms/send"
    assert call["headers"]["api-key"] == "api-key-123"
    assert call["json"] == {
        "sender": "AcmeGH",
        "message": "Your parcel is on the way.",
        "recipients": ["+233209876543"],
    }


async def test_a_long_sender_id_is_trimmed_rather_than_refused(
    sent: list[dict],
) -> None:
    """The networks cap it at eleven characters. Refusing to text somebody about
    a real delivery because their brand name is twelve would be the wrong
    trade — the sender ID is cosmetic and the parcel is not."""
    await ArkeselSmsSender("k", "AcmeCouriersGhanaLimited").send("+233200000000", "hi")
    assert sent[0]["json"]["sender"] == "AcmeCouriersGhana"[:SENDER_ID_MAX]
    assert len(sent[0]["json"]["sender"]) == SENDER_ID_MAX


@pytest.mark.parametrize(
    ("status", "code", "reason"),
    [
        (200, "1007", "insufficient_balance"),
        (200, "1008", "insufficient_balance"),
        (200, "1003", "sender_id_blocked"),
        (200, "1004", "gateway_not_active"),
        (401, "", "provider_rejected"),
        (422, "", "provider_rejected"),
    ],
)
async def test_each_failure_arrives_as_its_own_reason(
    sent: list[dict], monkeypatch: pytest.MonkeyPatch, status: int, code: str, reason: str
) -> None:
    async def failing_post(self, url, *, json=None, headers=None, **kwargs):
        return httpx.Response(
            status,
            json={"code": code, "message": "nope"} if code else {"message": "nope"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", failing_post)

    with pytest.raises(ProviderError) as caught:
        await ArkeselSmsSender("k", "AcmeGH").send("+233200000000", "hi")
    assert caught.value.details["reason"] == reason


async def test_a_200_carrying_a_failure_code_is_still_a_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The body carries the verdict, so the status alone is not success —
    the mistake that would let a fleet's texts fail silently for a week."""

    async def broke_post(self, url, *, json=None, headers=None, **kwargs):
        return httpx.Response(
            200,
            json={"code": "1007", "message": "Insufficient balance"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", broke_post)
    with pytest.raises(ProviderError):
        await ArkeselSmsSender("k", "AcmeGH").send("+233200000000", "hi")


async def test_a_network_failure_is_a_provider_error_not_a_crash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def dead_post(self, url, **kwargs):
        raise httpx.ConnectError("no route to host")

    monkeypatch.setattr(httpx.AsyncClient, "post", dead_post)
    with pytest.raises(ProviderError):
        await ArkeselSmsSender("k", "AcmeGH").send("+233200000000", "hi")


# -- the verifier owns its own codes ----------------------------------------


async def test_the_verifier_mints_texts_and_checks_its_own_code(
    sent: list[dict], fake_redis
) -> None:
    """Twilio Verify owned the codes; a plain aggregator does not, so this path
    mints and stores them. A real behaviour change on the login path, not just a
    swapped vendor."""
    verifier = ArkeselSmsVerifier("k", "AcmeGH", code_store=OtpCodeStore(fake_redis))
    await verifier.send_code("+233209876543")

    code = _code_in(sent[0])
    assert len(code) == 6, "the code has to actually be in the text we sent"

    wrong = "999999" if code != "999999" else "111111"
    assert await verifier.check_code("+233209876543", wrong) is False
    assert await verifier.check_code("+233209876543", code) is True


async def test_a_code_works_once(sent: list[dict], fake_redis) -> None:
    """A code read over somebody's shoulder is worthless the moment its owner
    has used it — which is why success consumes it rather than letting it age
    out."""
    store = OtpCodeStore(fake_redis)
    verifier = ArkeselSmsVerifier("k", "AcmeGH", code_store=store)
    await verifier.send_code("+233209876543")
    code = _code_in(sent[0])

    assert await verifier.check_code("+233209876543", code) is True
    assert await verifier.check_code("+233209876543", code) is False


async def test_asking_for_a_second_code_invalidates_the_first(
    sent: list[dict], fake_redis
) -> None:
    """Otherwise every resend widens the window instead of refreshing it."""
    verifier = ArkeselSmsVerifier("k", "AcmeGH", code_store=OtpCodeStore(fake_redis))
    await verifier.send_code("+233209876543")
    first = _code_in(sent[0])
    await verifier.send_code("+233209876543")
    second = _code_in(sent[1])

    if first != second:  # a 1-in-a-million collision is not a failure
        assert await verifier.check_code("+233209876543", first) is False
    assert await verifier.check_code("+233209876543", second) is True


async def test_a_wrong_number_never_matches(sent: list[dict], fake_redis) -> None:
    verifier = ArkeselSmsVerifier("k", "AcmeGH", code_store=OtpCodeStore(fake_redis))
    await verifier.send_code("+233209876543")
    assert await verifier.check_code("+233201111111", _code_in(sent[0])) is False


async def test_a_code_is_stored_hashed_and_expires(fake_redis) -> None:
    store = OtpCodeStore(fake_redis)
    await store.put("+233209876543", "123456")

    stored = await fake_redis.get("otp:+233209876543")
    assert stored is not None
    assert "123456" not in stored
    ttl = await fake_redis.ttl("otp:+233209876543")
    assert 0 < ttl <= CODE_TTL_S
