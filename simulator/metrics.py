"""Outcome recording and invariant checks.

Driving traffic proves nothing unless outcomes are measured. ARCHITECTURE.md notes
the backend "has no load test of dispatch under contention" — this is where that
gap gets closed.

Dispatch offers a delivery to exactly one rider at a time (``limit=1``), so two
riders never race for the same offer head-on. Contention shows up two other ways,
and both are recorded here:

* ``accept_conflicts`` — a rider accepting an offer that already lapsed and was
  handed to someone else. ``--accept-delay 16`` forces it. This is what checks the
  WATCH/MULTI atomicity of ``OfferStore.claim_offer``.
* ``accepted_by`` — the set of riders whose accept the backend acknowledged. It
  must never hold more than one, whatever the timing. That is the hard invariant.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

TERMINAL = frozenset({"delivered", "cancelled", "expired"})


@dataclass
class DeliveryRecord:
    delivery_id: str
    created_at: float | None = None
    first_offer_at: float | None = None
    accepted_at: float | None = None
    delivered_at: float | None = None
    terminal: str | None = None
    #: Riders whose accept call the backend acknowledged. Must never exceed one.
    accepted_by: set[str] = field(default_factory=set)
    offered_to: set[str] = field(default_factory=set)
    location_frames: int = 0

    def _delta(self, end: float | None) -> float | None:
        if self.created_at is None or end is None:
            return None
        return end - self.created_at

    @property
    def time_to_first_offer(self) -> float | None:
        return self._delta(self.first_offer_at)

    @property
    def time_to_accept(self) -> float | None:
        return self._delta(self.accepted_at)

    @property
    def time_to_delivered(self) -> float | None:
        return self._delta(self.delivered_at)


class Metrics:
    def __init__(self) -> None:
        self.deliveries: dict[str, DeliveryRecord] = {}
        self.offers_received = 0
        self.offers_accepted = 0
        self.offers_declined = 0
        self.accept_conflicts = 0
        self.started_at = time.monotonic()

    def _rec(self, delivery_id: str) -> DeliveryRecord:
        # An offer can reach a rider before the sender's POST response returns, so
        # records are created lazily by whichever side observes the delivery first.
        return self.deliveries.setdefault(delivery_id, DeliveryRecord(delivery_id))

    # ----- sender side -------------------------------------------------------

    def record_created(self, delivery_id: str) -> None:
        rec = self._rec(delivery_id)
        if rec.created_at is None:
            rec.created_at = time.monotonic()

    def record_event(self, delivery_id: str, status: str) -> None:
        rec = self._rec(delivery_id)
        now = time.monotonic()
        if status == "accepted" and rec.accepted_at is None:
            rec.accepted_at = now
        elif status == "delivered":
            rec.delivered_at = now
        if status in TERMINAL:
            rec.terminal = status

    def record_location_frame(self, delivery_id: str) -> None:
        self._rec(delivery_id).location_frames += 1

    def record_sender_timeout(self, delivery_id: str) -> None:
        rec = self._rec(delivery_id)
        if rec.terminal is None:
            rec.terminal = "timeout"

    # ----- rider side --------------------------------------------------------

    def record_offer(self, delivery_id: str, rider_id: str) -> None:
        rec = self._rec(delivery_id)
        self.offers_received += 1
        rec.offered_to.add(rider_id)
        if rec.first_offer_at is None:
            rec.first_offer_at = time.monotonic()

    def record_accept(self, delivery_id: str, rider_id: str) -> None:
        self.offers_accepted += 1
        self._rec(delivery_id).accepted_by.add(rider_id)

    def record_decline(self, delivery_id: str) -> None:
        self.offers_declined += 1
        self._rec(delivery_id)

    def record_conflict(self, delivery_id: str) -> None:
        self.accept_conflicts += 1
        self._rec(delivery_id)

    # ----- reporting ---------------------------------------------------------

    def violations(self) -> list[str]:
        """Hard invariants. A non-empty list means the backend misbehaved."""
        out: list[str] = []
        for rec in self.deliveries.values():
            if len(rec.accepted_by) > 1:
                out.append(
                    f"delivery {rec.delivery_id[:8]} was accepted by "
                    f"{len(rec.accepted_by)} riders: {sorted(rec.accepted_by)}"
                )
            if rec.terminal == "delivered" and rec.location_frames == 0:
                out.append(
                    f"delivery {rec.delivery_id[:8]} was delivered but the sender "
                    "received no live location frames"
                )
            if rec.terminal == "timeout":
                out.append(
                    f"delivery {rec.delivery_id[:8]} never reached a terminal status"
                )
        return out

    def _terminals(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for rec in self.deliveries.values():
            counts[rec.terminal or "in_flight"] = counts.get(rec.terminal or "in_flight", 0) + 1
        return counts

    def summary(self, *, osrm_calls: int = 0, osrm_cache_hits: int = 0, osrm_fallbacks: int = 0) -> str:
        def stat(values: list[float]) -> str:
            if not values:
                return "     -"
            return f"{min(values):5.1f} / {sum(values) / len(values):5.1f} / {max(values):5.1f}"

        offers = [r.time_to_first_offer for r in self.deliveries.values()]
        accepts = [r.time_to_accept for r in self.deliveries.values()]
        delivers = [r.time_to_delivered for r in self.deliveries.values()]

        lines = [
            "",
            "=" * 66,
            f"  SIMULATION SUMMARY   ({time.monotonic() - self.started_at:.1f}s wall clock)",
            "=" * 66,
            f"  deliveries created      {len(self.deliveries)}",
        ]
        for status, count in sorted(self._terminals().items()):
            lines.append(f"    {status:<20}  {count}")

        lines += [
            "",
            f"  offers received         {self.offers_received}",
            f"  offers accepted         {self.offers_accepted}",
            f"  offers declined         {self.offers_declined}",
            f"  accept conflicts (409)  {self.accept_conflicts}",
            "",
            "  latency (s)             min /   avg /   max",
            f"    to first offer      {stat([v for v in offers if v is not None])}",
            f"    to accept           {stat([v for v in accepts if v is not None])}",
            f"    to delivered        {stat([v for v in delivers if v is not None])}",
            "",
            f"  live GPS frames         {sum(r.location_frames for r in self.deliveries.values())}",
            f"  osrm calls / cached / fallback   {osrm_calls} / {osrm_cache_hits} / {osrm_fallbacks}",
            "=" * 66,
        ]

        if self.offers_received == 0 and self.deliveries:
            lines += [
                "  DIAGNOSTIC: no offer ever reached a rider. Two causes, in order",
                "  of likelihood:",
                "",
                "  1. Every rider sat further than DISPATCH_RADIUS_MAX_KM (8km) from",
                "     the pickup, so dispatch widened to the cap and gave up. Check the",
                "     'riders within 8km' line each sender logs at booking time. Using",
                "     --bbox wide does this on purpose.",
                "",
                "  2. Nothing is consuming the Celery queue, so dispatch never ran:",
                "       cd backend && celery -A app.core.celery_app:celery_app worker -l info",
                "     Confirm with: docker compose logs worker | grep dispatch_delivery",
                "",
                "  3. The dispatch task raced the booking transaction and read the",
                "     delivery as None. DeliveryService.create enqueues the Celery task",
                "     before get_session() commits, so a fast worker sees no row and",
                "     returns silently — the delivery then hangs PENDING forever (it",
                "     cannot even expire, since expiry is checked inside dispatch()).",
                "=" * 66,
            ]

        violations = self.violations()
        if violations:
            lines.append("  INVARIANT VIOLATIONS")
            lines += [f"    - {v}" for v in violations]
            lines.append("=" * 66)
        else:
            lines.append("  invariants: OK (no delivery double-assigned)")
            lines.append("=" * 66)

        return "\n".join(lines)
