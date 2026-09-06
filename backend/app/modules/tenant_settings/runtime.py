"""The bridge that makes stored settings behave like configuration.

Every service in the app takes a :class:`~app.core.config.Settings` and reads its
fields at call time. Rather than teach each one about the database, this loads
the settings row and returns a ``Settings`` with those values overlaid — so an
operator's change reaches `pricing`, `dispatch`, `riders`, the geo provider and
everything else without a single call site changing.

**No caching.** :func:`get_runtime_settings` is a FastAPI dependency, and FastAPI
caches dependency results within a request, so one request costs exactly one
primary-key lookup on a one-row table however many services ask for settings. A
change is therefore live on the very next request, with no TTL to tune and no
invalidation to get wrong. If that lookup ever shows up in a profile, a cache can
go behind this function without callers noticing.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import DbSession
from app.modules.tenant_settings.credentials import provider_settings
from app.modules.tenant_settings.models import SETTINGS_FIELD_BY_COLUMN, TenantSettings
from app.modules.tenant_settings.repository import TenantSettingsRepository


def overrides(row: TenantSettings) -> dict[str, object]:
    """The stored row as ``Settings`` field overrides."""
    values: dict[str, object] = {}
    for column, field in SETTINGS_FIELD_BY_COLUMN.items():
        value = getattr(row, column)
        # "" is how the column spells "no country restriction"; config spells
        # the same thing None, and ``build_geo_provider`` reads config.
        if column == "maps_country_code":
            value = value or None
        values[field] = value
    return values


async def load_runtime_settings(session: AsyncSession) -> Settings:
    """Config with this fleet's own values overlaid.

    Usable anywhere there's a session — including the Celery workers, which run
    outside a request and would otherwise only ever see the environment.

    Carries the fleet's **provider credentials** too, decrypted, which is what
    makes ``build_geo_provider`` and ``build_sms_sender`` per-tenant without
    either factory learning about tenancy: they read a key off ``Settings``, and
    the key they read is now this fleet's where it set one and ours where it did
    not. Two tenants in one process therefore get two different providers.

    The result is short-lived and internal — it is never what the console reads
    back, because :class:`TenantSettingsRead` enumerates its own fields and the
    credential columns are not among them.
    """
    settings = get_settings()
    row = await TenantSettingsRepository(session).get_or_create(settings)
    return provider_settings(row, settings.model_copy(update=overrides(row)))


async def get_runtime_settings(session: DbSession) -> Settings:
    return await load_runtime_settings(session)


RuntimeSettingsDep = Annotated[Settings, Depends(get_runtime_settings)]
