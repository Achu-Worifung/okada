"""The one tenant endpoint that needs no session.

The console's sign-in page and the public tracking page both have to wear a
fleet's colours *before* anyone has authenticated — that is the whole point of
white-labelling. So this is unauthenticated by necessity, and kept as thin as
that allows: a display name, a logo, a colour and a support number.

Nothing operational is reachable here. Anyone who can guess a slug can read
this, and a slug is a subdomain, so it must be safe for a stranger to hold.
"""
from __future__ import annotations

from fastapi import APIRouter, Path, Response

from app.modules.fleet.schemas import PublicBrandingRead
from app.modules.tenants.deps import TenantServiceDep

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/tenants/{slug}/branding", response_model=PublicBrandingRead)
async def public_branding(
    service: TenantServiceDep,
    response: Response,
    slug: str = Path(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$"),
) -> PublicBrandingRead:
    """A fleet's presentation, for a page that has no session yet.

    Readable from any origin, like the public tracking payload: a fleet's own
    site may embed a tracking page, and there is nothing here that a curl could
    not already fetch.
    """
    tenant = await service.public_branding(slug)
    response.headers["Access-Control-Allow-Origin"] = "*"
    return PublicBrandingRead(
        slug=tenant.slug,
        display_name=tenant.app_display_name or tenant.name,
        logo_url=tenant.logo_url,
        primary_color=tenant.primary_color,
        support_phone=tenant.support_phone,
    )
