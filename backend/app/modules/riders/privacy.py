"""Location privacy for the public "nearby riders" map.

The sender's home map shows ambient okada dots. Returning exact rider
coordinates there would broadcast every online rider's precise position to any
authenticated user — and, because the distance is measured from the caller's
own point, would let a client triangulate a rider exactly across a few queries.

So the public path exposes only a **coarsened** position: each rider is snapped
to a fixed ~``_NEARBY_PRECISION_M`` grid, and the distance is recomputed to that
snapped point. The snap is query-independent (it depends only on the rider's
true position, not the caller), so repeated or multi-point queries all return
the same fuzzed location rather than converging on the truth.

Dispatch matching does **not** use this — it reads the exact GEO position from
``RiderLocationStore.nearby`` directly, so matching accuracy is unaffected.
"""
from __future__ import annotations

import math

# Grid resolution the public map exposes riders at. ~200 m balances a useful
# "riders are around here" signal against not pinpointing anyone.
_NEARBY_PRECISION_M = 200.0
_M_PER_DEG_LAT = 111_320.0


def snap_position(
    lat: float, lng: float, *, precision_m: float = _NEARBY_PRECISION_M
) -> tuple[float, float]:
    """Snap a coordinate to a fixed ~``precision_m`` grid (query-independent)."""
    lat_step = precision_m / _M_PER_DEG_LAT
    lng_step = precision_m / (_M_PER_DEG_LAT * max(math.cos(math.radians(lat)), 1e-9))
    return round(lat / lat_step) * lat_step, round(lng / lng_step) * lng_step


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in kilometres between two points."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    )
    return r * 2 * math.asin(math.sqrt(a))
