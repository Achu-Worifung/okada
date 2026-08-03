"""Business logic for platform settings — the runtime launch-mode controls."""
from __future__ import annotations

from app.core.config import Settings
from app.modules.platform.models import PlatformSettings
from app.modules.platform.repository import PlatformSettingsRepository
from app.modules.platform.schemas import PlatformSettingsUpdate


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

    async def update(self, payload: PlatformSettingsUpdate) -> PlatformSettings:
        row = await self.get()
        data = payload.model_dump(exclude_unset=True)
        if "hourly_pay_enabled" in data:
            row.hourly_pay_enabled = data["hourly_pay_enabled"]
        if "hourly_rate" in data:
            row.hourly_rate = data["hourly_rate"]
        await self._repo.session.flush()
        return row
