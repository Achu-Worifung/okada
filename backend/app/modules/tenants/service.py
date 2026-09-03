"""Reading and editing the fleet a request belongs to."""
from __future__ import annotations

from datetime import UTC, datetime

from app.core.exceptions import NotFoundError
from app.core.tenancy import active_tenant_id, bypass_tenant_scope
from app.modules.enums import SenderIdStatus
from app.modules.fleet.schemas import FleetBrandingUpdate
from app.modules.tenants.models import Tenant
from app.modules.tenants.repository import TenantRepository


class TenantService:
    def __init__(self, repository: TenantRepository) -> None:
        self._repository = repository

    async def current(self) -> Tenant:
        """The fleet this request belongs to.

        Fetched by id rather than taken from the session, so it reflects a
        change made a moment ago by a colleague in another browser.
        """
        tenant = await self._repository.get(active_tenant_id())
        if tenant is None:  # pragma: no cover - a bound tenant always exists
            raise NotFoundError("Fleet not found.")
        return tenant

    async def update_branding(self, payload: FleetBrandingUpdate) -> Tenant:
        tenant = await self.current()
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(tenant, field, value)
        return tenant

    async def public_branding(self, slug: str) -> Tenant:
        """Branding for a caller with no session — a sign-in page, or a
        recipient opening a tracking link.

        Reads across tenants because it must: nobody has said which fleet they
        belong to yet, and the slug in the URL is the whole of the question.
        Only the handful of presentational fields in ``PublicBrandingRead`` ever
        leave this method.

        An unknown slug is a plain 404 with no detail. The set of slugs is the
        set of subdomains, which is to say the customer list — so "no such
        fleet" and "that fleet exists but told us nothing" must read the same.
        """
        with bypass_tenant_scope():
            tenant = await self._repository.get_by_slug(slug)
        if tenant is None:
            raise NotFoundError("Not found.")
        return tenant

    async def apply_for_sender_id(self, sender_id: str) -> Tenant:
        """Record that this fleet has asked the networks for its own brand name.

        We cannot approve it — the mobile networks do, over roughly four weeks
        (risk C3). All this owns is the paper trail: what was asked for, and
        when, so the console can say "pending since the 3rd" instead of leaving
        a fleet wondering whether anyone ever filed it.
        """
        tenant = await self.current()
        tenant.sms_sender_id = sender_id.strip()
        tenant.sms_sender_id_status = SenderIdStatus.PENDING
        tenant.sms_sender_id_applied_at = datetime.now(UTC)
        return tenant
