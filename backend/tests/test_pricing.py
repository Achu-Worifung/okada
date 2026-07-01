"""Unit tests for the pure pricing service."""
from __future__ import annotations

from app.core.config import Settings
from app.modules.pricing.service import PricingService


def _service(**overrides: float) -> PricingService:
    base = dict(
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
