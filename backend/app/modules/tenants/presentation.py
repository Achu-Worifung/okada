"""How a fleet appears to somebody who is not our customer.

There are two audiences for the words this system sends, and confusing them is
the thing this module exists to stop.

**Fleet operators are ours.** They signed a contract with us, they sign in to
our console, and our emails to them say OkadaDrop because that is who is
writing. Nothing here applies to them.

**Recipients are not.** A person waiting for a package in Accra is the customer
of *the fleet's* customer. They chose a shop, the shop chose a courier, and we
are two removes further back than anyone in that chain has any reason to know
about. Texting them our name — which is exactly what
``proof.py`` did, in every recipient SMS this system has ever sent — is both a
broken white-label promise and, per risk **A9**, evidence in the wrong
direction about what kind of company we are. We are not the carrier. Our name
on the message says otherwise.

So every recipient-facing string is built from a :class:`FleetPresence`, and
there is exactly one way to get one.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.tenancy import active_tenant_id
from app.modules.tenants.repository import TenantRepository


@dataclass(frozen=True)
class FleetPresence:
    """The fleet's name and where its tracking pages live."""

    name: str
    tracking_base: str

    def tracking_link(self, delivery_id: uuid.UUID) -> str:
        return f"{self.tracking_base}/track/{delivery_id}"


def _tracking_base(slug: str | None, settings: Settings) -> str:
    """Where this fleet's public pages live.

    ``{slug}.{console_base_domain}`` when a base domain is configured, so a
    recipient's link reads as the fleet's own address and never ours.

    Without one — development, and the deployment as it stands today — it falls
    back to the single global ``web_base_url``. That keeps every link already
    sitting in somebody's messages working, which matters: a tracking SMS is
    read days after it is sent, and breaking old links to fix branding would
    trade a cosmetic problem for a real one.
    """
    base = (settings.console_base_domain or "").strip().strip("/")
    if not base or not slug:
        return settings.web_base_url.rstrip("/")
    scheme = "http" if base.startswith("localhost") or ":" in base else "https"
    return f"{scheme}://{slug}.{base}"


async def fleet_presence(session: AsyncSession, settings: Settings) -> FleetPresence:
    """How the fleet this request belongs to should introduce itself.

    One primary-key read per message sent, uncached for the same reason
    ``load_runtime_settings`` is (risk D7): a cache keyed wrongly here would put
    one fleet's name on another fleet's delivery, and there is no amount of
    saved latency worth that.
    """
    tenant = await TenantRepository(session).get(active_tenant_id())
    if tenant is None:  # pragma: no cover - a bound tenant always exists
        return FleetPresence(
            name=settings.app_name, tracking_base=settings.web_base_url.rstrip("/")
        )
    return FleetPresence(
        # ``app_display_name`` is what the fleet chose to be called; ``name`` is
        # what we filed them under. Prefer theirs.
        name=tenant.app_display_name or tenant.name,
        tracking_base=_tracking_base(tenant.slug, settings),
    )
