"""Standing a new fleet up: the one write path that creates a tenant.

Every operational row in this database belongs to a tenant, and until this
module there was no code that made one — a fleet went live by someone typing
``INSERT`` into psql. That is the gap between the pricing page and the product
(risk: an onboarding step that only exists as tribal knowledge is one a tired
operator gets wrong at 2am).

What "provision a fleet" means, concretely, is three rows written together:

* the :class:`~app.modules.tenants.models.Tenant` itself — name, subdomain slug,
  plan, and the licence/insurance references that make "the fleet is the
  courier, we licence software" a documented fact rather than a claim (A9);
* a service-account :class:`~app.modules.users.models.User` — the identity every
  API key on the fleet authenticates as, exactly as self-serve signup creates
  one;
* the owner's :class:`~app.modules.fleet.models.FleetUser`, role OWNER, with a
  server-generated temporary password returned **once** to whoever ran the
  provisioning call, to be read to the customer on the onboarding call. There is
  no self-serve password change yet, so this is deliberately a hand-off, not a
  self-service flow.

**The tenancy dance is the subtle part.** ``users`` and ``fleet_users`` carry a
PostgreSQL row-level-security policy of ``WITH CHECK (tenant_id =
current_setting('app.tenant_id'))``. That GUC is bound once when the transaction
opens, to whatever tenant the request arrived as (the founding tenant, for an
admin call). Inserting the new fleet's own rows under that GUC is refused. So
after the ``Tenant`` row exists — ``tenants`` has no policy, being what
everything else is scoped *to* — this rebinds both the application context and
the transaction GUC to the new tenant for the remainder of the unit of work.
``set_config(..., is_local => true)`` reverts on commit or rollback, so nothing
leaks to the next request off the pooled connection (D3).
"""
from __future__ import annotations

import re
import secrets
import uuid
from datetime import date, datetime

import anyio.to_thread
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.tenancy import current_tenant_id, rebind_transaction_tenant
from app.modules.api_keys.service import ApiKeyService
from app.modules.email.service import EmailVerificationService
from app.modules.enums import BillingMode, EmailAudience, FleetRole, PlanTier, TenantStatus
from app.modules.fleet.models import FleetUser
from app.modules.fleet.repository import FleetUserRepository
from app.modules.fleet.schemas import normalise_email
from app.modules.fleet.security import hash_password
from app.modules.tenants.models import Tenant
from app.modules.tenants.repository import PlanRepository, TenantRepository
from app.modules.tenants.seed import PLAN_IDS

# A DNS label: lowercase alphanumeric and hyphens, no leading or trailing
# hyphen, 3–63 characters. The slug becomes ``<slug>.<base-domain>``, so
# anything a browser or a certificate authority would reject has to be rejected
# here first.
_SLUG_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{1,61}[a-z0-9])?$")

# Slugs that would collide with our own hostnames or with a path the marketing
# site and ops console already own. A fleet slugged ``www`` or ``admin`` is
# unreachable and unrecoverable, so the answer is "pick another name", loudly,
# before the row exists.
RESERVED_SLUGS: frozenset[str] = frozenset(
    {
        "www",
        "api",
        "app",
        "admin",
        "console",
        "track",
        "tracking",
        "mail",
        "smtp",
        "imap",
        "ns",
        "ns1",
        "ns2",
        "static",
        "assets",
        "cdn",
        "img",
        "media",
        "dashboard",
        "developers",
        "developer",
        "docs",
        "status",
        "billing",
        "pay",
        "payments",
        "support",
        "help",
        "blog",
        "okadadrop",
        "fleetos",
        "fleet",
        "internal",
        "staging",
        "test",
        "demo",
    }
)

# Grouped so it can be read aloud on a call without ambiguity, and drawn from an
# alphabet with no 0/O or 1/l/I. ~62 bits of entropy across four groups.
_PW_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"

# The reverse of PLAN_IDS: a tenant only stores the plan's id, so reading its
# tier back out for the console needs this the other way round.
_PLAN_TIER_BY_ID: dict[uuid.UUID, PlanTier] = {
    plan_id: PlanTier(tier) for tier, plan_id in PLAN_IDS.items()
}


def _temporary_password() -> str:
    groups = [
        "".join(secrets.choice(_PW_ALPHABET) for _ in range(4)) for _ in range(4)
    ]
    return "-".join(groups)


class TenantProvisionRequest(BaseModel):
    """What an operator supplies to stand a fleet up.

    The compliance fields are optional on the wire but present in the form on
    purpose: omitting the licence reference for a design-partner still in
    diligence should be a visible choice, not a field nobody was shown.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=3, max_length=63)
    owner_email: str = Field(min_length=3, max_length=255)
    plan_tier: PlanTier

    legal_name: str | None = Field(default=None, max_length=200)
    support_phone: str | None = Field(default=None, max_length=32)
    courier_licence_ref: str | None = Field(default=None, max_length=120)
    licence_expires_at: date | None = None
    insurance_ref: str | None = Field(default=None, max_length=120)

    @field_validator("slug")
    @classmethod
    def _check_slug(cls, value: str) -> str:
        slug = value.strip().lower()
        if not _SLUG_RE.match(slug):
            raise ValueError(
                "The slug must be 3–63 characters, lowercase letters, digits "
                "and hyphens, and cannot start or end with a hyphen."
            )
        if slug in RESERVED_SLUGS:
            raise ValueError(f"'{slug}' is reserved. Choose another.")
        return slug

    @field_validator("owner_email")
    @classmethod
    def _normalise_owner_email(cls, value: str) -> str:
        return normalise_email(value)


class ProvisionedTenantRead(BaseModel):
    """The one-time result of provisioning.

    ``temporary_password`` is here and nowhere else — it is not stored in
    readable form and there is no endpoint that returns it again.
    """

    tenant_id: uuid.UUID
    slug: str
    name: str
    status: TenantStatus
    plan_tier: PlanTier
    owner_email: str
    temporary_password: str
    console_url_hint: str


class TenantUpdateRequest(BaseModel):
    """What an operator may change about a fleet after it exists.

    Every field is optional and a field left out of the payload is left
    alone — a PATCH, not a PUT, following the same shape as
    ``TenantSettingsUpdate``. The slug is deliberately absent: it's the
    console subdomain, "immutable in practice" per ``Tenant.slug``'s own
    docstring, since changing it breaks every bookmark the fleet has. The
    owner's login and service account aren't here either — this edits the
    tenant row provisioning wrote, not the accounts it created alongside it.
    """

    # Extras forbidden rather than ignored, so a stray "slug" in the payload
    # is a 422 telling the caller it can't be changed here, not a silent no-op.
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    legal_name: str | None = Field(default=None, max_length=200)
    support_phone: str | None = Field(default=None, max_length=32)
    status: TenantStatus | None = None
    plan_tier: PlanTier | None = None
    billing_mode: BillingMode | None = None
    courier_licence_ref: str | None = Field(default=None, max_length=120)
    licence_expires_at: date | None = None
    insurance_ref: str | None = Field(default=None, max_length=120)


class TenantDetailRead(BaseModel):
    """A fleet's full record — the detail behind the thin roster row
    (:class:`~app.modules.tenants.impersonation_service.TenantSummary`),
    carrying what there actually is to edit."""

    id: uuid.UUID
    slug: str
    name: str
    legal_name: str | None
    status: TenantStatus
    billing_mode: BillingMode
    plan_tier: PlanTier | None
    support_phone: str | None
    courier_licence_ref: str | None
    licence_expires_at: date | None
    insurance_ref: str | None
    created_at: datetime


class TenantProvisioningService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        tenants: TenantRepository,
        plans: PlanRepository,
        accounts: FleetUserRepository,
        api_keys: ApiKeyService,
        verifications: EmailVerificationService,
        settings: Settings,
    ) -> None:
        self._session = session
        self._tenants = tenants
        self._plans = plans
        self._accounts = accounts
        self._api_keys = api_keys
        self._verifications = verifications
        self._settings = settings

    async def provision(
        self, payload: TenantProvisionRequest
    ) -> ProvisionedTenantRead:
        # ``tenants`` is a global table, so this lookup needs no scope games —
        # and a clean 409 reads better than an IntegrityError surfaced raw.
        if await self._tenants.get_by_slug(payload.slug) is not None:
            raise ConflictError(f"The slug '{payload.slug}' is already taken.")

        plan_id = PLAN_IDS[payload.plan_tier.value]
        if await self._plans.get(plan_id) is None:  # pragma: no cover - seeded
            raise ValidationError(
                f"Plan '{payload.plan_tier.value}' is not configured on this "
                "deployment."
            )

        # The id is generated here rather than left to the column default
        # because the next step needs it *before* any tenant-scoped insert.
        tenant_id = uuid.uuid4()
        tenant = Tenant(
            id=tenant_id,
            name=payload.name,
            slug=payload.slug,
            legal_name=payload.legal_name,
            status=TenantStatus.TRIAL,
            plan_id=plan_id,
            app_display_name=payload.name,
            support_phone=payload.support_phone,
            courier_licence_ref=payload.courier_licence_ref,
            licence_expires_at=payload.licence_expires_at,
            insurance_ref=payload.insurance_ref,
        )
        self._session.add(tenant)
        await self._session.flush()

        # From here on this unit of work belongs to the new fleet: the context
        # var drives the ``tenant_id`` column default, and the GUC satisfies
        # row-level security on ``users`` and ``fleet_users``. The bind is
        # unwound in ``finally`` — leaving ``current_tenant_id`` pointing at the
        # new fleet past the end of this call is a latent hazard on any caller
        # that shares a context (an in-process test, a background job), where a
        # later unrelated query would silently run scoped to a fleet it has
        # nothing to do with.
        token = current_tenant_id.set(tenant_id)
        try:
            await rebind_transaction_tenant(self._session, tenant_id)

            partner = await self._api_keys.create_service_account(payload.name)

            temporary_password = _temporary_password()
            password_hash = await anyio.to_thread.run_sync(
                lambda: hash_password(
                    temporary_password,
                    iterations=self._settings.developer_password_iterations,
                )
            )
            owner = await self._accounts.add(
                FleetUser(
                    email=payload.owner_email,
                    password_hash=password_hash,
                    company=payload.name,
                    user_id=partner.id,
                    role=FleetRole.OWNER,
                )
            )

            # Best effort: a mail-provider hiccup must not fail a provisioning
            # call that has already written three rows. The owner can be sent a
            # fresh link from the console once they are in.
            await self._verifications.send_verification(
                audience=EmailAudience.FLEET,
                account_id=owner.id,
                email=owner.email,
                display_name=payload.name,
                enforce_cooldown=False,
                best_effort=True,
            )

            return ProvisionedTenantRead(
                tenant_id=tenant_id,
                slug=tenant.slug,
                name=tenant.name,
                status=tenant.status,
                plan_tier=payload.plan_tier,
                owner_email=owner.email,
                temporary_password=temporary_password,
                console_url_hint=self._console_url_hint(tenant.slug),
            )
        finally:
            current_tenant_id.reset(token)

    def _console_url_hint(self, slug: str) -> str:
        """Where the owner signs in.

        A real URL when ``console_base_domain`` is configured (the multi-tenant
        deployment), and an unmistakable placeholder when it is not — so a value
        that reads back as ``<console_base_domain not set>`` is never mailed to a
        customer as if it were an address.
        """
        domain = self._settings.console_base_domain or "<console_base_domain not set>"
        return f"https://{slug}.{domain}/console"

    async def get_detail(self, tenant_id: uuid.UUID) -> TenantDetailRead:
        """One fleet's full record, for the console that can now edit it."""
        tenant = await self._tenants.get(tenant_id)
        if tenant is None:
            raise NotFoundError("Fleet not found.")
        return self._to_detail(tenant)

    async def update(
        self, tenant_id: uuid.UUID, payload: TenantUpdateRequest
    ) -> TenantDetailRead:
        """Change what an operator can about a fleet after it exists.

        ``tenants`` carries no row-level-security policy — it is what
        everything else is scoped *to* — so this needs no tenant binding, only
        the id: the same reason :meth:`provision` and
        :class:`~app.modules.tenants.impersonation_service.ImpersonationService`
        read and write it directly.
        """
        tenant = await self._tenants.get(tenant_id)
        if tenant is None:
            raise NotFoundError("Fleet not found.")

        changes = payload.model_dump(exclude_unset=True)

        if changes.get("plan_tier") is not None:
            tier: PlanTier = changes["plan_tier"]
            plan_id = PLAN_IDS[tier.value]
            if await self._plans.get(plan_id) is None:  # pragma: no cover - seeded
                raise ValidationError(
                    f"Plan '{tier.value}' is not configured on this deployment."
                )
            tenant.plan_id = plan_id

        # Non-nullable columns: an explicit null in the payload is meaningless
        # (the database would refuse it), so treat it the same as "not sent".
        for field in ("name", "status", "billing_mode"):
            if changes.get(field) is not None:
                setattr(tenant, field, changes[field])

        # Nullable columns: an explicit null here is a real instruction —
        # clear the licence reference pending renewal, drop a support number
        # that's gone stale — so it's honoured, not treated as "leave alone".
        for field in (
            "legal_name",
            "support_phone",
            "courier_licence_ref",
            "licence_expires_at",
            "insurance_ref",
        ):
            if field in changes:
                setattr(tenant, field, changes[field])

        await self._session.flush()
        return self._to_detail(tenant)

    @staticmethod
    def _to_detail(tenant: Tenant) -> TenantDetailRead:
        return TenantDetailRead(
            id=tenant.id,
            slug=tenant.slug,
            name=tenant.name,
            legal_name=tenant.legal_name,
            status=tenant.status,
            billing_mode=tenant.billing_mode,
            plan_tier=_PLAN_TIER_BY_ID.get(tenant.plan_id) if tenant.plan_id else None,
            support_phone=tenant.support_phone,
            courier_licence_ref=tenant.courier_licence_ref,
            licence_expires_at=tenant.licence_expires_at,
            insurance_ref=tenant.insurance_ref,
            created_at=tenant.created_at,
        )
