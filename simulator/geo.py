"""Coordinates, great-circle distance, and arc-length interpolation along a route.

Everything outside :mod:`simulator.osrm` speaks :class:`LatLng`. OSRM speaks
``(lng, lat)``; that inversion is confined to the OSRM client so it cannot leak.
"""
from __future__ import annotations

import math
import random
from bisect import bisect_right
from dataclasses import dataclass

from simulator.config import BBox

EARTH_RADIUS_KM = 6371.0088


@dataclass(frozen=True, slots=True)
class LatLng:
    lat: float
    lng: float

    def __str__(self) -> str:  # pragma: no cover - logging affordance
        return f"({self.lat:.5f}, {self.lng:.5f})"


def haversine_km(a: LatLng, b: LatLng) -> float:
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    dlat = lat2 - lat1
    dlng = math.radians(b.lng - a.lng)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


class Route:
    """A polyline with precomputed cumulative distances, sampled by arc length.

    Sampling by *distance* rather than by vertex index is what makes movement
    look like driving: OSRM emits vertices unevenly (dense at junctions, sparse
    on long straights), so stepping index-by-index would make the rider lurch.
    """

    __slots__ = ("points", "_cum")

    def __init__(self, points: list[LatLng]) -> None:
        if not points:
            raise ValueError("a route needs at least one point")
        self.points = points
        self._cum = [0.0]
        for a, b in zip(points, points[1:]):
            self._cum.append(self._cum[-1] + haversine_km(a, b))

    @property
    def length_km(self) -> float:
        return self._cum[-1]

    def point_at(self, km: float) -> LatLng:
        """The point ``km`` along the route, clamped to the endpoints."""
        if km <= 0 or len(self.points) == 1:
            return self.points[0]
        if km >= self.length_km:
            return self.points[-1]

        i = bisect_right(self._cum, km) - 1
        segment = self._cum[i + 1] - self._cum[i]
        t = 0.0 if segment == 0 else (km - self._cum[i]) / segment
        a, b = self.points[i], self.points[i + 1]
        return LatLng(a.lat + (b.lat - a.lat) * t, a.lng + (b.lng - a.lng) * t)


def straight_line(origin: LatLng, dest: LatLng, points: int = 50) -> Route:
    """A densified straight segment — the offline/fallback stand-in for a real route."""
    n = max(points - 1, 1)
    return Route(
        [
            LatLng(
                origin.lat + (dest.lat - origin.lat) * (i / n),
                origin.lng + (dest.lng - origin.lng) * (i / n),
            )
            for i in range(points)
        ]
    )


def random_point_in_bbox(rng: random.Random, bbox: BBox) -> LatLng:
    return LatLng(
        rng.uniform(bbox.min_lat, bbox.max_lat),
        rng.uniform(bbox.min_lng, bbox.max_lng),
    )


def nearest_landmark(
    point: LatLng, landmarks: tuple[tuple[str, float, float], ...]
) -> str:
    """Name the closest landmark, so generated bookings carry plausible addresses."""
    return min(landmarks, key=lambda lm: haversine_km(point, LatLng(lm[1], lm[2])))[0]
