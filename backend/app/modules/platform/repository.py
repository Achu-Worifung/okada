"""Data access for the platform-settings singleton."""
from __future__ import annotations

from sqlalchemy import select

from app.core.config import Settings
from app.core.repository import BaseRepository
from app.modules.platform.models import (
    SEED_SOURCE_BY_COLUMN,
    SETTINGS_FIELD_BY_COLUMN,
    PlatformSettings,
    PlatformSettingsAudit,
)


def seed_values(settings: Settings) -> dict[str, object]:
    """The column values a fresh row starts from, read off the config object.

    Environment variables are the *initial* value of each knob and nothing more:
    once the row exists this is never consulted again, and the admin console owns
    the value.
    """
    values: dict[str, object] = {}
    for column, field in SETTINGS_FIELD_BY_COLUMN.items():
        value = getattr(settings, SEED_SOURCE_BY_COLUMN.get(column, field))
        # ``maps_country_code`` is None-for-worldwide in config but a non-null
        # column here, so the two spellings of "unrestricted" meet at "".
        if column == "maps_country_code":
            value = value or ""
        values[column] = value
    return values


class PlatformSettingsRepository(BaseRepository[PlatformSettings]):
    model = PlatformSettings

    async def get_or_create(self, settings: Settings) -> PlatformSettings:
        """This fleet's settings row, seeded from config on first read.

        No longer a singleton, and no longer found by a fixed id. Each tenant
        owns its own rate card, dispatch tuning and verification policy, so the
        lookup is "the row belonging to the active tenant" — which the tenant
        filter in :mod:`app.core.tenancy` already expresses, leaving nothing to
        spell out here.

        Reading by ``SETTINGS_ID`` was the previous shape and would now fail in
        a way worth describing, because it is the trap this method exists to
        avoid: the filter would hide the founding tenant's row from every other
        tenant, the code would conclude none existed, and the insert would
        collide on that same fixed primary key. A second fleet could not read
        its own settings *or* create them.

        Deliberately uncached. FastAPI caches dependency results within a
        request, so this costs one indexed lookup per request however many
        services ask for settings — and a cache keyed on anything but the
        tenant would silently price one fleet's deliveries with another's rate
        card (risk D7). There is no cache here to key wrongly.
        """
        result = await self.session.execute(select(PlatformSettings).limit(1))
        row = result.scalar_one_or_none()
        if row is None:
            row = await self.add(PlatformSettings(**seed_values(settings)))
        return row

    async def recent_audit(self, *, limit: int) -> list[PlatformSettingsAudit]:
        """The change log, newest first."""
        result = await self.session.execute(
            select(PlatformSettingsAudit)
            .order_by(PlatformSettingsAudit.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
