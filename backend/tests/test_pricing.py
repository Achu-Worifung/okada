"""Unit tests for the pure pricing service and quote locking."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import Settings
from app.core.exceptions import ValidationError
from app.modules.pricing.quote_lock import QuoteLockError, decode_quote
from app.modules.pricing.service import PricingService


def _service(**overrides: object) -> PricingService:
    base: dict[str, object] = dict(
        pricing_base_fare=10.0,
        pricing_per_km=1.94,
        pricing_service_fee=2.0,
        pricing_min_fare=12.0,
    )
    base.update(overrides)
    return PricingService(Settings(**base))


def test_quote_itemises_fare() -> None:
    fare = _service().quote(6.2)
    assert fare.base_fare == 10.0
    assert fare.service_fee == 2.0
    assert fare.distance_km == 6.2
    assert fare.distance_fee == round(6.2 * 1.94, 2)
    assert fare.total_fare == round(10.0 + fare.distance_fee + 2.0, 2)


def test_quote_applies_minimum_fare() -> None:
    fare = _service(pricing_min_fare=50.0).quote(0.5)
    assert fare.total_fare == 50.0


def test_quote_is_deterministic() -> None:
    assert _service().quote(3.3) == _service().quote(3.3)


# ----- quote locking --------------------------------------------------------


def test_issue_quote_carries_the_fare_and_a_token() -> None:
    service = _service()
    issued = service.issue_quote(6.2)
    plain = service.quote(6.2)
    # Same fare fields as the pure quote, plus a lock.
    assert issued.total_fare == plain.total_fare
    assert issued.distance_km == plain.distance_km
    assert issued.quote_token
    assert issued.expires_at > datetime.now(UTC)


def test_redeem_returns_the_locked_fare_despite_a_rate_change() -> None:
    """The whole point: the price the customer was shown holds at booking, even
    after the rate card moves under a dynamic-pricing change."""
    issued = _service().issue_quote(6.2)
    # An operator (or surge) raises every rate before the customer books.
    dearer = _service(
        pricing_base_fare=25.0, pricing_per_km=9.0, pricing_service_fee=8.0
    )
    # Re-quoting now would be far more expensive...
    assert dearer.quote(6.2).total_fare > issued.total_fare
    # ...but redeeming the token still charges exactly what was quoted.
    locked = dearer.redeem(issued.quote_token, distance_km=6.2)
    assert locked.total_fare == issued.total_fare


def test_redeem_is_idempotent() -> None:
    service = _service()
    issued = service.issue_quote(6.2)
    first = service.redeem(issued.quote_token, distance_km=6.2)
    second = service.redeem(issued.quote_token, distance_km=6.2)
    # The same token always resolves to the same fare, however often it's read.
    assert first == second
    assert first.total_fare == issued.total_fare


def test_redeem_rejects_a_tampered_token() -> None:
    service = _service()
    issued = service.issue_quote(6.2)
    payload_b64, signature = issued.quote_token.split(".", 1)
    forged = f"{payload_b64}.{'A' * len(signature)}"
    with pytest.raises(ValidationError):
        service.redeem(forged, distance_km=6.2)


def test_redeem_rejects_a_token_signed_with_another_secret() -> None:
    issued = _service(jwt_secret="secret-a").issue_quote(6.2)
    with pytest.raises(ValidationError):
        _service(jwt_secret="secret-b").redeem(issued.quote_token, distance_km=6.2)


def test_redeem_rejects_an_expired_token() -> None:
    service = _service(pricing_quote_ttl_seconds=1)
    issued = service.issue_quote(6.2)
    # decode with a clock past the expiry
    with pytest.raises(QuoteLockError):
        decode_quote(
            issued.quote_token,
            distance_km=6.2,
            secret=service._settings.jwt_secret,
            now=datetime.now(UTC) + timedelta(seconds=5),
        )


def test_redeem_rejects_a_materially_different_route() -> None:
    """A short-route quote can't be replayed to underpay a much longer trip."""
    service = _service()
    issued = service.issue_quote(3.0)
    with pytest.raises(ValidationError):
        service.redeem(issued.quote_token, distance_km=25.0)


def test_redeem_tolerates_small_distance_jitter() -> None:
    service = _service()
    issued = service.issue_quote(6.2)
    # A few metres of provider wobble is fine — the fare still holds.
    locked = service.redeem(issued.quote_token, distance_km=6.24)
    assert locked.total_fare == issued.total_fare
