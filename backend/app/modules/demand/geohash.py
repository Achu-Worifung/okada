"""Geohash encoding — the cell identity the demand aggregate groups by.

A geohash is a base-32 string produced by interleaving the bits of a binary
search on latitude and longitude, so every character narrows the box. Two
properties are what this module needs and ``snap_position``
(:mod:`app.modules.riders.privacy`) can't give: the cell has a **stable string
key** to group by, and it has **exact corner bounds** the rider app can draw as
a polygon.

Precision 6 (the default) is a cell of roughly 1.2 km × 0.6 km — the grain at
which "ride over to that part of town" is a sensible instruction, and coarse
enough that an aggregate over it isn't about any one person.

Pure Python on purpose: no geo dependency is in ``pyproject.toml`` and sixty
lines don't justify adding one.
"""
from __future__ import annotations

from dataclasses import dataclass

# Base-32 as geohash defines it: digits then lowercase letters, with a, i, l and
# o removed so the alphabet has no visually ambiguous pairs.
_BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"
_DECODE = {char: index for index, char in enumerate(_BASE32)}


@dataclass(frozen=True, slots=True)
class CellBounds:
    """The corners of a geohash cell, in degrees."""

    south: float
    north: float
    west: float
    east: float

    @property
    def center(self) -> tuple[float, float]:
        """The cell's midpoint as ``(lat, lng)``."""
        return (self.south + self.north) / 2, (self.west + self.east) / 2


def encode(lat: float, lng: float, precision: int = 6) -> str:
    """The geohash of ``precision`` characters containing ``(lat, lng)``."""
    lat_range = [-90.0, 90.0]
    lng_range = [-180.0, 180.0]
    geohash: list[str] = []
    bits = 0
    bit_count = 0
    # Longitude takes the first bit of each pair, then they alternate.
    use_lng = True

    while len(geohash) < precision:
        span = lng_range if use_lng else lat_range
        value = lng if use_lng else lat
        mid = (span[0] + span[1]) / 2
        if value >= mid:
            bits = (bits << 1) | 1
            span[0] = mid
        else:
            bits <<= 1
            span[1] = mid
        use_lng = not use_lng

        bit_count += 1
        if bit_count == 5:
            geohash.append(_BASE32[bits])
            bits = 0
            bit_count = 0

    return "".join(geohash)


def bounds(geohash: str) -> CellBounds:
    """The box a geohash covers — the inverse of :func:`encode`.

    Raises ``ValueError`` on a character outside the geohash alphabet, so a
    corrupted key fails loudly rather than decoding to somewhere in the sea.
    """
    lat_range = [-90.0, 90.0]
    lng_range = [-180.0, 180.0]
    use_lng = True

    for char in geohash:
        try:
            value = _DECODE[char]
        except KeyError:
            raise ValueError(f"{char!r} is not a geohash character") from None
        # Each character carries five bits, most significant first.
        for shift in range(4, -1, -1):
            bit = (value >> shift) & 1
            span = lng_range if use_lng else lat_range
            mid = (span[0] + span[1]) / 2
            if bit:
                span[0] = mid
            else:
                span[1] = mid
            use_lng = not use_lng

    return CellBounds(
        south=lat_range[0], north=lat_range[1], west=lng_range[0], east=lng_range[1]
    )
