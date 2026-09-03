"""A fleet's own provider credentials, read at the point of use.

Kept apart from :mod:`app.modules.tenant_settings.runtime` on purpose. That
module overlays stored settings onto a ``Settings`` object which is then passed
around freely and serialised back to the console — exactly the wrong place for a
decrypted API key to live. So credentials never join the overlay: they are
fetched here, decrypted, used, and dropped.

The choice this expresses is §3.4's "bring your own, or we provide them on a
higher tier": a Starter tenant configures its own aggregator account and its
cost is its own; a Pro tenant runs on ours as part of what it pays for. Falling
back to our keys when a tenant has set none is what makes the second half work.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings, get_settings
from app.core.secrets import decrypt
from app.modules.tenant_settings.models import TenantSettings


@dataclass(frozen=True, slots=True)
class TenantCredentials:
    """What this fleet's provider calls should authenticate with.

    Every field is already resolved — the fleet's own key where it set one, ours
    otherwise — so callers never repeat the fallback and never accidentally
    check only one of the two.
    """

    sms_provider: str
    sms_api_key: str | None
    maps_api_key: str | None
    locationiq_api_key: str | None
    ghanapost_resolver_url: str | None
    #: True when the fleet is spending its own provider account rather than
    #: ours. The metering in §3.4 point 6 needs this: a send on a tenant's own
    #: credentials costs *us* nothing and must not be recorded as if it did.
    byo_sms: bool


def credentials_for(
    row: TenantSettings, settings: Settings | None = None
) -> TenantCredentials:
    settings = settings or get_settings()
    sms_key = decrypt(row.sms_api_key_encrypted, settings)
    return TenantCredentials(
        sms_provider=row.sms_provider or settings.sms_provider,
        sms_api_key=sms_key or settings.arkesel_api_key,
        maps_api_key=(
            decrypt(row.maps_api_key_encrypted, settings)
            or settings.google_maps_api_key
        ),
        locationiq_api_key=(
            decrypt(row.locationiq_api_key_encrypted, settings)
            or settings.locationiq_api_key
        ),
        ghanapost_resolver_url=(
            row.ghanapost_resolver_url or settings.ghanapost_resolver_url or None
        ),
        byo_sms=bool(sms_key),
    )


def provider_settings(
    row: TenantSettings, settings: Settings
) -> Settings:
    """``settings`` with this fleet's credentials substituted in.

    The bridge to the existing factories, which all take a ``Settings`` and read
    ``google_maps_api_key`` / ``arkesel_api_key`` off it. Handing them a copy
    carrying the tenant's keys makes ``build_geo_provider`` and
    ``build_sms_sender`` per-tenant with **no change to either factory** — the
    per-tenant selection §3.4 asks for, at the cost of one model_copy.

    Short-lived by construction: the result is built inside a request, used to
    construct one provider, and discarded. It is never the object returned to
    the console.
    """
    creds = credentials_for(row, settings)
    return settings.model_copy(
        update={
            "sms_provider": creds.sms_provider,
            "arkesel_api_key": creds.sms_api_key,
            "google_maps_api_key": creds.maps_api_key,
            "locationiq_api_key": creds.locationiq_api_key,
            "ghanapost_resolver_url": creds.ghanapost_resolver_url,
        }
    )
