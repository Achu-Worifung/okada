"""The Integrations surface: a fleet's own provider accounts.

Separate from the settings API rather than a section of it, and that separation
is the security property. ``TenantSettingsUpdate`` is filtered through
``SETTINGS_FIELD_BY_COLUMN``, so credentials cannot be written by that route
even by accident; ``TenantSettingsRead`` enumerates its own fields, so they
cannot be read by it either. Two doors, and only this one opens onto secrets.

**Secrets are write-only.** A caller sends a key and afterwards sees a masked
stub and a "replace" action — never the stored value. Nobody needs to read a
credential back out of a console; the only reason to offer it is convenience,
and the cost is that anyone who borrows a signed-in laptop harvests every
provider account the fleet owns.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings, get_settings
from app.core.secrets import encrypt, mask
from app.modules.tenant_settings.models import TenantSettings, TenantSettingsAudit
from app.modules.tenant_settings.repository import TenantSettingsRepository

#: Payload field → the column it writes. Only these are writable here.
_SECRET_COLUMNS: dict[str, str] = {
    "sms_api_key": "sms_api_key_encrypted",
    "maps_api_key": "maps_api_key_encrypted",
    "locationiq_api_key": "locationiq_api_key_encrypted",
}

_PLAIN_COLUMNS: tuple[str, ...] = ("sms_provider", "ghanapost_resolver_url")


class IntegrationsRead(BaseModel):
    """What the fleet is running on, and what it is costing them.

    The ``*_set`` booleans matter more than the masks: "we are using your
    account" and "we are using ours" is the question a fleet actually has, and a
    masked stub answers it only by implication.
    """

    model_config = ConfigDict(from_attributes=True)

    sms_provider: str
    sms_api_key_set: bool
    sms_api_key_hint: str | None
    maps_api_key_set: bool
    maps_api_key_hint: str | None
    locationiq_api_key_set: bool
    locationiq_api_key_hint: str | None
    ghanapost_resolver_url: str


class IntegrationsUpdate(BaseModel):
    """Partial. An empty string clears a credential; omitting it leaves it be.

    The distinction is deliberate and is the only way to express "stop using my
    account" — omission cannot mean that, because it is what every unrelated
    edit sends.
    """

    model_config = ConfigDict(extra="forbid")

    sms_provider: str | None = Field(default=None, max_length=20)
    sms_api_key: str | None = Field(default=None, max_length=500)
    maps_api_key: str | None = Field(default=None, max_length=500)
    locationiq_api_key: str | None = Field(default=None, max_length=500)
    ghanapost_resolver_url: str | None = Field(default=None, max_length=500)


def read_integrations(
    row: TenantSettings, settings: Settings | None = None
) -> IntegrationsRead:
    settings = settings or get_settings()

    def hint(column: str) -> str | None:
        return mask(getattr(row, column), settings)

    return IntegrationsRead(
        sms_provider=row.sms_provider or settings.sms_provider,
        sms_api_key_set=bool(row.sms_api_key_encrypted),
        sms_api_key_hint=hint("sms_api_key_encrypted"),
        maps_api_key_set=bool(row.maps_api_key_encrypted),
        maps_api_key_hint=hint("maps_api_key_encrypted"),
        locationiq_api_key_set=bool(row.locationiq_api_key_encrypted),
        locationiq_api_key_hint=hint("locationiq_api_key_encrypted"),
        ghanapost_resolver_url=row.ghanapost_resolver_url,
    )


class IntegrationsService:
    def __init__(self, repo: TenantSettingsRepository) -> None:
        self._repo = repo

    async def read(self) -> IntegrationsRead:
        settings = get_settings()
        return read_integrations(await self._repo.get_or_create(settings), settings)

    async def update(
        self, payload: IntegrationsUpdate, *, actor: str = "unknown"
    ) -> IntegrationsRead:
        settings = get_settings()
        row = await self._repo.get_or_create(settings)
        changes = payload.model_dump(exclude_unset=True)

        for field, column in _SECRET_COLUMNS.items():
            if field not in changes or changes[field] is None:
                continue
            value = changes[field].strip()
            setattr(row, column, encrypt(value, settings) if value else "")
            # Audited, because "who put a key on this fleet's account" is a real
            # question — but never with the value, in either column. An audit
            # log is read far more widely than the table it describes, so
            # writing the secret here would undo the encryption beside it.
            self._audit(column, "set" if value else "cleared", actor)

        for field in _PLAIN_COLUMNS:
            if field not in changes or changes[field] is None:
                continue
            value = changes[field].strip()
            before = getattr(row, field)
            if before == value:
                continue
            setattr(row, field, value)
            self._audit(field, value or "(cleared)", actor)

        await self._repo.session.flush()
        return read_integrations(row, settings)

    def _audit(self, field: str, new_value: str, actor: str) -> None:
        # ``old_value`` is left empty rather than filled in. For a plain field
        # the previous value is recoverable from the row before this one; for a
        # credential there is nothing safe to write, and a log that recorded the
        # *old* key would leak exactly what the new one is protected from.
        self._repo.session.add(
            TenantSettingsAudit(
                field=field, old_value="", new_value=new_value[:64], actor=actor
            )
        )
