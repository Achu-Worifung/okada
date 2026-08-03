"""Data access for the platform-settings singleton."""
from __future__ import annotations

from app.core.repository import BaseRepository
from app.modules.platform.models import SETTINGS_ID, PlatformSettings


class PlatformSettingsRepository(BaseRepository[PlatformSettings]):
    model = PlatformSettings

    async def get_or_create(
        self, *, hourly_pay_enabled: bool, hourly_rate: float
    ) -> PlatformSettings:
        """The singleton row, seeding it from the given defaults on first read."""
        row = await self.session.get(PlatformSettings, SETTINGS_ID)
        if row is None:
            row = await self.add(
                PlatformSettings(
                    id=SETTINGS_ID,
                    hourly_pay_enabled=hourly_pay_enabled,
                    hourly_rate=hourly_rate,
                )
            )
        return row
