"""Business logic for platform settings — the runtime operations controls."""
from __future__ import annotations

from app.core.config import Settings
from app.core.exceptions import ValidationError
from app.modules.tenant_settings.models import (
    SETTINGS_FIELD_BY_COLUMN,
    TenantSettings,
    TenantSettingsAudit,
)
from app.modules.tenant_settings.repository import TenantSettingsRepository
from app.modules.tenant_settings.schemas import TenantSettingsRead, TenantSettingsUpdate

#: The only columns where None is a meaningful stored value ("no search bias").
_NULLABLE = frozenset({"maps_bias_lat", "maps_bias_lng"})


def _render(value: object) -> str:
    """A stored value as audit-log text."""
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, str):
        return value or "worldwide"
    return f"{value:g}" if isinstance(value, float) else str(value)


class TenantSettingsService:
    def __init__(
        self, repository: TenantSettingsRepository, settings: Settings
    ) -> None:
        self._repo = repository
        self._settings = settings

    async def get(self) -> TenantSettings:
        """The current settings, seeded from config the first time it's read."""
        return await self._repo.get_or_create(self._settings)

    def _read(self, row: TenantSettings) -> TenantSettingsRead:
        return TenantSettingsRead(
            **{c: getattr(row, c) for c in SETTINGS_FIELD_BY_COLUMN},
            # Production enforces verification whatever the stored toggle says,
            # so the console can show the switch as overridden rather than
            # letting an operator believe they turned it off.
            verification_enforced=(
                row.require_rider_verification or self._settings.is_production
            ),
        )

    async def read(self) -> TenantSettingsRead:
        return self._read(await self.get())

    async def update(
        self, payload: TenantSettingsUpdate, *, actor: str = "unknown"
    ) -> TenantSettingsRead:
        row = await self.get()
        changes = payload.model_dump(exclude_unset=True)
        # Only ever write columns the mapping knows about — the schema forbids
        # extras, and this makes that structural rather than a second guess.
        changes = {
            k: v
            for k, v in changes.items()
            # An explicit null clears the search bias, the only pair of columns
            # where "unset" is a real value. Everywhere else it would null a
            # non-nullable column, so treat it as "leave alone".
            if k in SETTINGS_FIELD_BY_COLUMN and (v is not None or k in _NULLABLE)
        }
        _check_consistent(row, changes)

        for field, value in changes.items():
            before = getattr(row, field)
            if before == value:
                continue
            setattr(row, field, value)
            self._repo.session.add(
                TenantSettingsAudit(
                    field=field,
                    old_value=_render(before),
                    new_value=_render(value),
                    actor=actor,
                )
            )
        await self._repo.session.flush()
        return self._read(row)

    async def recent_changes(self, *, limit: int = 50) -> list[TenantSettingsAudit]:
        return await self._repo.recent_audit(limit=limit)


def _check_consistent(row: TenantSettings, changes: dict[str, object]) -> None:
    """Reject combinations that are individually in range but jointly broken.

    Checked against the *merged* result, not the payload: a partial update that
    only moves one side of a pair would otherwise slip past.
    """

    def after(field: str) -> float:
        return float(changes.get(field, getattr(row, field)))  # type: ignore[arg-type]

    if after("dispatch_radius_max_km") < after("dispatch_radius_km"):
        raise ValidationError(
            "The maximum search radius can't be smaller than the starting radius."
        )
    if after("dispatch_deadline_s") < after("dispatch_offer_timeout_s"):
        raise ValidationError(
            "The dispatch deadline has to be at least as long as one offer "
            "timeout, or a delivery expires before the first rider can answer."
        )
    # Escrow only works if every disputable fare is still on the platform when
    # it gets disputed. Let the filing window outrun the clearing period and a
    # sender can open a case against money the rider has already withdrawn:
    # the hold finds nothing to hold, and an upheld dispute has to claw back
    # from future earnings instead of simply not paying out. A clearing period
    # of 0 switches holding off entirely and is allowed — that is an explicit
    # "we accept the risk", not the silent version.
    clearing = after("payout_clearing_hours")
    window = after("dispute_window_hours")
    if clearing > 0 and window > clearing:
        raise ValidationError(
            "The reporting window can't be longer than the payout clearing "
            "period, or a delivery could be disputed after its fare has already "
            "been paid out. Raise the clearing period first."
        )

    # Half a coordinate is not a location, so the pair is set or cleared together.
    bias_lat = changes.get("maps_bias_lat", row.maps_bias_lat)
    bias_lng = changes.get("maps_bias_lng", row.maps_bias_lng)
    if (bias_lat is None) != (bias_lng is None):
        raise ValidationError(
            "Set both the search bias latitude and longitude, or clear both."
        )
