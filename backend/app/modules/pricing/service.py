"""Fare calculation and quote locking.

``quote`` is pure and deterministic: a function of distance and the configured
rate card only, with no I/O, so it is trivially unit-testable. Distance is
supplied by the caller (resolved via the geo provider).

``issue_quote``/``redeem`` wrap that pure fare in a signed, time-boxed token so a
price shown to a customer holds until they book, even if the rate card changes in
between — see :mod:`app.modules.pricing.quote_lock`. The fare maths itself is
untouched by locking.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.core.exceptions import ValidationError
from app.modules.pricing.quote_lock import (
    QuoteLockError,
    decode_quote,
    encode_quote,
)
from app.modules.pricing.schemas import FareBreakdown, FareQuote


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

    def issue_quote(self, distance_km: float) -> FareQuote:
        """Price the route and hand back a fare the customer can lock in.

        The returned ``quote_token`` carries a signed copy of this fare; passing
        it to :meth:`redeem` at booking charges exactly this price, so a rate
        change between now and booking cannot move it. Honoured until
        ``expires_at`` (``pricing_quote_ttl_seconds`` from now).
        """
        breakdown = self.quote(distance_km)
        issued_at = datetime.now(UTC)
        expires_at = issued_at + timedelta(
            seconds=self._settings.pricing_quote_ttl_seconds
        )
        quote_id = uuid.uuid4().hex
        token = encode_quote(
            breakdown,
            quote_id=quote_id,
            issued_at=issued_at,
            expires_at=expires_at,
            secret=self._settings.jwt_secret,
        )
        return FareQuote(
            **breakdown.model_dump(),
            quote_id=quote_id,
            quote_token=token,
            expires_at=expires_at,
        )

    def redeem(self, quote_token: str, *, distance_km: float) -> FareBreakdown:
        """Return the fare locked into a quote token, for the given booking route.

        Raises :class:`~app.core.exceptions.ValidationError` if the token is
        invalid, tampered with, expired, or was issued for a materially different
        route — in every case the client should re-quote rather than book.
        """
        try:
            return decode_quote(
                quote_token,
                distance_km=distance_km,
                secret=self._settings.jwt_secret,
            )
        except QuoteLockError as exc:
            raise ValidationError(exc.reason, details={"quote": "invalid"}) from exc
