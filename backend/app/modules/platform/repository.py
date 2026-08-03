"""Data access for the platform-settings singleton."""
from __future__ import annotations

from sqlalchemy import select

from app.core.config import Settings
from app.core.repository import BaseRepository
from app.modules.platform.models import (
    SEED_SOURCE_BY_COLUMN,
    SETTINGS_FIELD_BY_COLUMN,
    SETTINGS_ID,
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
        """The singleton row, seeded from config on first read."""
        row = await self.session.get(PlatformSettings, SETTINGS_ID)
        if row is None:
            row = await self.add(
                PlatformSettings(id=SETTINGS_ID, **seed_values(settings))
            )
        return row

    async def recent_audit(self, *, limit: int) -> list[PlatformSettingsAudit]:
        """The change log, newest first."""
        result = await self.session.execute(
            select(PlatformSettingsAudit)
            .order_by(PlatformSettingsAudit.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
