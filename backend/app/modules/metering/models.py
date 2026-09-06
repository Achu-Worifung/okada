"""The record of every provider call we paid for.

Risk C1 happened because nobody could see it happening. The cost of a delivery
was spread across a Twilio bill, a Google bill and an assumption, and the
assumption was wrong by a factor of six. A margin you cannot see is a margin you
find out about from an invoice.

So every billable provider call writes a row here, attributed to the fleet that
caused it. Two things fall out of that which are not obvious:

* **The spend cap becomes possible.** You cannot stop at 100% of a budget you
  are not counting.
* **Pass-through billing becomes honest.** A fleet on our managed SMS allowance
  can be shown what it actually used, line by line, rather than a number we
  assert.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped
from app.modules.enums import UsageKind


def _utcnow() -> datetime:
    return datetime.now(UTC)


class UsageEvent(TenantScoped, UUIDPrimaryKeyMixin, Base):
    """One metered thing that happened, and what it cost us.

    Append-only. Nothing here is ever corrected in place — a wrong row is
    answered with another row, because this is the evidence behind an invoice.
    """

    __tablename__ = "usage_events"
    __table_args__ = (
        # Idempotency. A retried Celery task or a replayed webhook must not
        # bill a fleet twice for one text, and "at least once" is the delivery
        # guarantee everything upstream of here actually offers.
        UniqueConstraint(
            "tenant_id", "external_event_id", name="uq_usage_events_external"
        ),
        # The two questions asked of this table: "what has this fleet spent
        # this month" (the cap) and "what is on this invoice" (billing).
        Index("ix_usage_events_tenant_occurred", "tenant_id", "occurred_at"),
    )

    kind: Mapped[UsageKind] = mapped_column(
        str_enum(UsageKind, "usage_kind"), nullable=False
    )
    # The delivery that caused it, where there was one. NULL for a bulk
    # announcement or a login OTP, which belong to a fleet but to no job.
    delivery_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("deliveries.id", ondelete="SET NULL"), index=True, nullable=True
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True, nullable=False
    )
    #: What it cost **us**, in minor units of our own currency. Zero when the
    #: fleet is spending its own provider account — which is not the same as
    #: "free", and the distinction is the whole of the bring-your-own tier.
    provider_cost_minor: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    #: Caller-supplied dedupe key. Free-form because the natural key differs by
    #: kind: a delivery's recipient SMS is one per recipient per delivery, a
    #: geocode is one per query.
    external_event_id: Mapped[str] = mapped_column(String(200), nullable=False)
    #: Which provider actually served it, for reconciling against their invoice.
    provider: Mapped[str] = mapped_column(
        String(30), default="", server_default="", nullable=False
    )
    #: The invoice that has claimed this row, once one has. NULL means unbilled.
    #: This is what makes the nightly aggregation safe to re-run and stops a
    #: later period re-billing an earlier one's usage — the alternative, keying
    #: off a date range alone, double-bills the moment a job is retried across
    #: a period boundary.
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("invoices.id", ondelete="SET NULL"), index=True, nullable=True
    )


class GeocodeCache(TenantScoped, UUIDPrimaryKeyMixin, Base):
    """An address this fleet has already paid to resolve, once.

    The largest cost lever in the plan and the least glamorous. A courier
    delivers to the same pharmacy, the same office park, the same estate gate,
    week after week — and without this we pay to look each one up every single
    time. With it, the second delivery to an address costs nothing whatever the
    provider charges, which is also what makes the paid escalation affordable:
    you buy a hard address once, ever.

    Tenant-scoped like everything else, and here that is a confidentiality
    property as well as a correctness one: the set of addresses a fleet delivers
    to is its customer list, and a rival must not be able to probe for it.
    """

    __tablename__ = "geocode_cache"
    __table_args__ = (
        UniqueConstraint("tenant_id", "query_hash", name="uq_geocode_cache_query"),
    )

    #: Digest of the *normalised* query — trimmed, lower-cased, whitespace
    #: collapsed. "Osu Oxford St" and " osu  oxford st " are one address, and
    #: paying twice for them is precisely the problem this table exists to fix.
    query_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    #: The query as typed, kept for support ("why did this resolve there?").
    query: Mapped[str] = mapped_column(String(255), nullable=False)

    lat: Mapped[float] = mapped_column(nullable=False)
    lng: Mapped[float] = mapped_column(nullable=False)
    formatted_address: Mapped[str] = mapped_column(String(255), nullable=False)
    #: 0..1. A low-confidence hit is still cached — re-asking a provider that
    #: already gave a poor answer costs money to get the same poor answer — but
    #: it is what the escalation step keys on.
    confidence: Mapped[float] = mapped_column(default=1.0, nullable=False)
    #: Which step of the cascade produced it.
    source: Mapped[str] = mapped_column(String(30), nullable=False)

    hits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
