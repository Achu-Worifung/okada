"""Deciding whether a multi-drop order is one rider's route or several.

A batch of drop-offs that all head the same way (a coherent arc as seen from the
pickup) is one sensible route for a single rider. But if the packages diverge —
one north, one south — forcing a single rider to zig-zag across the city is
slow and expensive, so the order is split into separate deliveries, each
dispatched to its own rider.

The heuristic is directional: take the compass bearing from the pickup to each
drop, sort them around the circle, and cut wherever there's a wide empty angular
gap (``split_gap_deg``). Drops on the same side of such a gap ride together;
drops across it get their own rider. It's cheap, explainable, and matches the
"north vs south" intuition. (A route-distance/detour ratio is a possible future
refinement.)
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from app.modules.enums import PackageSize

# The minimum empty angular gap (degrees) between two groups of drops for them to
# be split onto different riders. 90° ≈ "roughly perpendicular or opposite"; a
# tighter fan of drops stays on one route.
SPLIT_GAP_DEG = 90.0


@dataclass(frozen=True, slots=True)
class Drop:
    """One drop-off, independent of whether it ends up a delivery's final
    destination or a waypoint."""

    address: str
    lat: float
    lng: float
    recipient_name: str
    recipient_phone: str
    package_size: PackageSize
    package_description: str | None = None


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in km — used to order a cluster's drops nearest-first."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return r * 2 * math.asin(math.sqrt(a))


def bearing_deg(from_lat: float, from_lng: float, to_lat: float, to_lng: float) -> float:
    """Initial compass bearing (0–360°, 0 = north) from one point to another."""
    p1, p2 = math.radians(from_lat), math.radians(to_lat)
    dlng = math.radians(to_lng - from_lng)
    y = math.sin(dlng) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dlng)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def cluster_drops(
    pickup_lat: float,
    pickup_lng: float,
    drops: list[Drop],
    *,
    split_gap_deg: float = SPLIT_GAP_DEG,
) -> list[list[Drop]]:
    """Partition drops into direction-coherent groups (one per rider).

    Returns one group (single rider) when the drops share a direction, or several
    when they diverge by more than ``split_gap_deg`` of empty bearing.
    """
    n = len(drops)
    if n <= 1:
        return [list(drops)]

    ranked = sorted(
        (bearing_deg(pickup_lat, pickup_lng, d.lat, d.lng), i)
        for i, d in enumerate(drops)
    )
    angles = [a for a, _ in ranked]
    order = [i for _, i in ranked]
    # Circular gap after each drop (the last wraps past 360° back to the first).
    gaps = [
        (angles[(k + 1) % n] + (360.0 if k + 1 == n else 0.0)) - angles[k]
        for k in range(n)
    ]

    big = [k for k in range(n) if gaps[k] >= split_gap_deg]
    if len(big) <= 1:
        # At most the one unavoidable "empty back" gap — a single coherent arc.
        return [[drops[i] for i in order]]

    # Start a fresh group just after the first wide gap, then cut at each one.
    start = (big[0] + 1) % n
    clusters: list[list[Drop]] = []
    current: list[Drop] = []
    for step in range(n):
        pos = (start + step) % n
        current.append(drops[order[pos]])
        if gaps[pos] >= split_gap_deg:
            clusters.append(current)
            current = []
    if current:
        clusters.append(current)
    return clusters
