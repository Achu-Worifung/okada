"""Simulation knobs, Accra geography, and the constants the backend imposes on us.

Several values here are not free choices — they are dictated by backend settings
and will break the simulation if raised. They are called out inline.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Backend-imposed constants (app/core/config.py). Mirrored, not guessed.
# ---------------------------------------------------------------------------

#: ``RIDER_PRESENCE_TTL_S``. A rider's presence key expires this many seconds
#: after their last ``POST /riders/location``, at which point ``nearby()`` drops
#: them from the GEO index and they stop receiving offers. The heartbeat interval
#: must stay comfortably under this.
PRESENCE_TTL_S = 15

#: ``DISPATCH_OFFER_TIMEOUT_S``. A rider must accept within this window.
OFFER_TIMEOUT_S = 15

#: ``DISPATCH_DEADLINE_S``. A delivery that finds no rider by now becomes EXPIRED.
DISPATCH_DEADLINE_S = 180

#: ``DISPATCH_RADIUS_MAX_KM``. Dispatch never looks further than this from pickup,
#: which is why the sampling bounding box has to be tight (see ACCRA_CORE).
DISPATCH_RADIUS_MAX_KM = 8.0

#: The fixed dev OTP served by the fake SMS verifier (app/providers/sms/fake.py).
OTP_CODE = "000000"


@dataclass(frozen=True, slots=True)
class BBox:
    min_lat: float
    max_lat: float
    min_lng: float
    max_lng: float


#: Osu / Labone / Ridge / Airport Residential. 0.05deg square: ~5.6km a side, so the
#: worst-case corner-to-corner distance is ~7.8km — just inside the backend's 8km
#: dispatch ceiling. Any rider can therefore reach any pickup. Widen this and
#: deliveries start expiring unmatched, which is a property of DISPATCH_RADIUS_MAX_KM,
#: not a bug. This is the default.
ACCRA_CORE = BBox(min_lat=5.555, max_lat=5.605, min_lng=-0.200, max_lng=-0.150)

#: Greater Accra, ~22km across. Deliberately wider than DISPATCH_RADIUS_MAX_KM so
#: pickups routinely strand every rider out of range — use it to exercise radius
#: widening and the EXPIRED path, not the happy path.
ACCRA_WIDE = BBox(min_lat=5.50, max_lat=5.70, min_lng=-0.30, max_lng=-0.05)

BBOXES = {"core": ACCRA_CORE, "wide": ACCRA_WIDE}

#: Real Accra places inside ACCRA_CORE. Riders spawn here; senders draw addresses
#: from the nearest entry so bookings read plausibly in the DB.
LANDMARKS: tuple[tuple[str, float, float], ...] = (
    ("Osu — Oxford Street, Accra", 5.5560, -0.1820),
    ("Labone — North Labone, Accra", 5.5620, -0.1720),
    ("Ridge — Ridge Roundabout, Accra", 5.5650, -0.1960),
    ("Adabraka — Farrar Avenue, Accra", 5.5620, -0.2100),
    ("Kwame Nkrumah Circle, Accra", 5.5710, -0.2070),
    ("Kaneshie — Kaneshie Market, Accra", 5.5680, -0.2350),
    ("Dzorwulu — Motorway Extension, Accra", 5.6050, -0.1990),
    ("Airport Residential Area, Accra", 5.6040, -0.1780),
    ("Accra Mall — Tetteh Quarshie, Accra", 5.6203, -0.1731),
    ("East Legon — A&C Mall, Accra", 5.6360, -0.1530),
    ("University of Ghana, Legon", 5.6500, -0.1870),
    ("Spintex Road — Coastal Estates, Accra", 5.6280, -0.1080),
)

PACKAGE_SIZES = ("small", "medium", "large")

RECIPIENTS = (
    ("Ama Mensah", "+233209876543"),
    ("Kofi Boateng", "+233241112233"),
    ("Akosua Darko", "+233270004455"),
    ("Yaw Owusu", "+233556677889"),
    ("Efua Asante", "+233208889900"),
)

PACKAGE_NOTES = (
    "Documents and a phone charger",
    "A pair of shoes, boxed",
    "Laptop — handle with care",
    "Groceries, keep upright",
    "Spare parts, small crate",
)


@dataclass(frozen=True, slots=True)
class Config:
    base_url: str = "http://127.0.0.1:8000"

    drivers: int = 5
    customers: int = 2
    deliveries_per_customer: int = 1

    #: Seconds between simulated GPS position updates.
    tick_s: float = 1.0
    #: Nominal riding speed. 25 km/h matches the backend's ETA assumption
    #: (_AVG_SPEED_KMH in app/modules/riders/location_store.py).
    speed_kmh: float = 25.0
    #: Wall-clock compression. At 1.0 a 5km leg really takes 12 minutes, which is
    #: useless for a test run. The rider covers ``speed_kmh * time_scale`` km/h.
    time_scale: float = 10.0

    #: Must stay well under PRESENCE_TTL_S. Decoupled from ``tick_s`` on purpose:
    #: movement cadence is a free parameter, presence is not.
    heartbeat_s: float = 4.0

    #: Probability a rider declines an offer it could have taken. Set to 1.0 to
    #: drive every delivery down the re-dispatch -> widen -> EXPIRED path.
    decline_prob: float = 0.0

    #: Stall before POSTing accept. Dispatch offers to exactly one rider at a time,
    #: so two riders never race for the same offer directly; a 409 arises when a
    #: rider accepts an offer that already lapsed (OFFER_TIMEOUT_S) and was handed
    #: on. Set this above OFFER_TIMEOUT_S to force that path and prove claim_offer
    #: refuses the stale winner.
    accept_delay_s: float = 0.0

    #: Skip OSRM entirely and move along straight lines. Isolates simulator bugs
    #: from third-party outages, and makes runs fully deterministic.
    offline: bool = False

    seed: int = 42
    bbox: BBox = ACCRA_CORE

    min_trip_km: float = 1.0
    #: Keeps a job finishing inside ``delivery_timeout_s`` at the default time_scale.
    max_trip_km: float = 6.0

    #: Riders need to be in the GEO index before the first booking lands, else
    #: delivery #1 always eats a radius-widening backoff.
    rider_start_delay_s: float = 2.0
    inter_arrival_s: float = 5.0

    #: How long a sender waits for a terminal status before giving up. Must exceed
    #: DISPATCH_DEADLINE_S or we would time out before the backend expires the job.
    delivery_timeout_s: float = 300.0

    rider_phone_prefix: str = "+2332410000"
    sender_phone_prefix: str = "+2332420000"

    cache_dir: Path = field(default_factory=lambda: Path(__file__).parent / ".cache")

    def __post_init__(self) -> None:
        if self.heartbeat_s >= PRESENCE_TTL_S:
            raise ValueError(
                f"heartbeat_s={self.heartbeat_s} >= presence TTL {PRESENCE_TTL_S}s; "
                "riders would age out of the GEO index between heartbeats."
            )
        if self.delivery_timeout_s <= DISPATCH_DEADLINE_S:
            raise ValueError(
                f"delivery_timeout_s={self.delivery_timeout_s} must exceed the backend's "
                f"dispatch deadline ({DISPATCH_DEADLINE_S}s), or senders give up first."
            )

    @property
    def api_base(self) -> str:
        return f"{self.base_url.rstrip('/')}/api/v1"

    @property
    def ws_base(self) -> str:
        base = self.base_url.rstrip("/")
        if base.startswith("https://"):
            return "wss://" + base[len("https://") :] + "/api/v1"
        return "ws://" + base.removeprefix("http://") + "/api/v1"

    @property
    def effective_kmh(self) -> float:
        return self.speed_kmh * self.time_scale
