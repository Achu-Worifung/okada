"""Business logic for platform settings — the runtime launch-mode controls."""
from __future__ import annotations

from app.core.config import Settings
from app.modules.platform.models import PlatformSettings
from app.modules.platform.repository import PlatformSettingsRepository
from app.modules.platform.schemas import PlatformSettingsRead, PlatformSettingsUpdate


class PlatformSettingsService:
    def __init__(
        self, repository: PlatformSettingsRepository, settings: Settings
    ) -> None:
        self._repo = repository
        self._settings = settings

    async def get(self) -> PlatformSettings:
        """The current settings, seeded from config the first time it's read."""
        return await self._repo.get_or_create(
            hourly_pay_enabled=self._settings.launch_hourly_pay,
            hourly_rate=self._settings.launch_hourly_rate,
        )

    def _read(self, row: PlatformSettings) -> PlatformSettingsRead:
        """The stored row plus the config-only values the console needs to read.

        ``default_region_rider_cap`` isn't operator-editable, so it lives in
        config rather than the table — but it has to travel with the settings
        payload, because it's the number the regions UI has to name.
        """
        return PlatformSettingsRead(
            hourly_pay_enabled=row.hourly_pay_enabled,
            hourly_rate=row.hourly_rate,
            default_region_rider_cap=self._settings.default_region_rider_cap,
        )

    async def read(self) -> PlatformSettingsRead:
        return self._read(await self.get())

    async def update(self, payload: PlatformSettingsUpdate) -> PlatformSettingsRead:
        row = await self.get()
        data = payload.model_dump(exclude_unset=True)
        if "hourly_pay_enabled" in data:
            row.hourly_pay_enabled = data["hourly_pay_enabled"]
        if "hourly_rate" in data:
            row.hourly_rate = data["hourly_rate"]
        await self._repo.session.flush()
        return self._read(row)
