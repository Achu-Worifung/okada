"""Fare calculation.

Pure and deterministic: ``quote`` is a function of distance and the configured
rate card only, with no I/O, so it is trivially unit-testable. Distance is
supplied by the caller (resolved via the geo provider).
"""
from __future__ import annotations

from app.core.config import Settings
from app.modules.pricing.schemas import FareBreakdown


class PricingService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def quote(self, distance_km: float) -> FareBreakdown:
        s = self._settings
        distance_fee = round(distance_km * s.pricing_per_km, 2)
        subtotal = s.pricing_base_fare + distance_fee + s.pricing_service_fee
        total = max(subtotal, s.pricing_min_fare)
        return FareBreakdown(
            base_fare=round(s.pricing_base_fare, 2),
            distance_km=round(distance_km, 2),
            distance_fee=distance_fee,
            service_fee=round(s.pricing_service_fee, 2),
            total_fare=round(total, 2),
        )
