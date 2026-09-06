"""What a fleet's plan lets it do.

Two dependencies, shaped exactly like
:func:`app.modules.fleet.roles.require_role` so a guarded route reads the same
way whichever kind of guard it carries.

Both raise :class:`~app.core.exceptions.PaymentRequiredError` (402) rather than
403, and the difference matters to the person reading the message: 403 in this
console means "you lack the role, ask an owner", and 402 means "your fleet lacks
the feature, upgrade". Same refusal, opposite remedies.

They land now, with only two call sites, because retrofitting entitlement checks
into thirty routers later is miserable — and because the two they do guard are
the ones that spend our money: masked-call minutes and rider capacity.
"""
from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends
from sqlalchemy import func, select

from app.core.exceptions import PaymentRequiredError
from app.core.security import DbSession
from app.core.tenancy import active_tenant_id
from app.modules.enums import PlanTier, UserRole
from app.modules.tenants.models import Plan, Tenant
from app.modules.users.models import User

#: Feature flag → the human name and the cheapest tier that includes it. Kept in
#: one place so an error can always say *which* plan fixes this: "not available
#: on your plan" without naming the remedy is an unanswerable message.
FEATURES: dict[str, tuple[str, PlanTier]] = {
    "masked_calls": ("Masked calling", PlanTier.PRO),
    "api_access": ("The Partner API", PlanTier.GROWTH),
    "whatsapp": ("WhatsApp messages", PlanTier.PRO),
    "managed_sms": ("SMS on our account", PlanTier.GROWTH),
    "premium_geocoding": ("Premium geocoding", PlanTier.PRO),
    "analytics": ("Analytics and the demand heatmap", PlanTier.PRO),
}


async def _plan(session: DbSession) -> Plan | None:
    tenant = await session.get(Tenant, active_tenant_id())
    if tenant is None or tenant.plan_id is None:
        return None
    return await session.get(Plan, tenant.plan_id)


def require_feature(feature: str) -> Callable:
    """Refuse a request whose plan does not include ``feature``.

    Registered on the router rather than checked inside a handler, so a route
    added to a guarded surface later is covered by construction. The clearest
    case is masked calling: Twilio Proxy bills us per minute, and nobody on
    Starter should be able to spend those minutes (risk C2).
    """
    label, minimum = FEATURES[feature]
    column = f"feature_{feature}"

    async def dependency(session: DbSession) -> None:
        plan = await _plan(session)
        if plan is None or not getattr(plan, column, False):
            raise PaymentRequiredError(
                f"{label} is not on your plan. It is included from {minimum.value}.",
                details={"feature": feature, "required_tier": minimum.value},
            )

    return Depends(dependency)


def require_capacity(resource: str) -> Callable:
    """Refuse to add one more ``resource`` than the plan allows.

    Checked when something is *added*, never while it works. A fleet on a
    ten-rider plan cannot onboard an eleventh, but riders one to ten keep
    riding — the refusal lands on an owner doing admin, not on a rider standing
    at a pickup with a parcel. A capacity limit that could strand a delivery
    would be a worse product than no limit at all.
    """
    if resource != "active_riders":  # pragma: no cover - one resource today
        raise ValueError(f"Unknown capacity: {resource}")

    async def dependency(session: DbSession) -> None:
        plan = await _plan(session)
        if plan is None or plan.max_active_riders is None:
            return  # unlimited, or no plan to enforce
        found = await session.execute(
            select(func.count(User.id)).where(User.role == UserRole.RIDER)
        )
        current = int(found.scalar_one())
        if current >= plan.max_active_riders:
            raise PaymentRequiredError(
                f"Your plan covers {plan.max_active_riders} riders and you have "
                f"{current}. Upgrade to add another.",
                details={
                    "resource": resource,
                    "limit": plan.max_active_riders,
                    "current": current,
                },
            )

    return Depends(dependency)


async def check_rider_capacity(session) -> None:  # noqa: ANN001 - AsyncSession
    """Refuse to admit one more rider than the plan covers.

    Called where a rider is **created**, not where one works. That placement is
    the whole design: riders already on the roster are never affected, so a
    capacity limit can never strand a delivery or a rider standing at a pickup —
    the refusal lands on an owner onboarding somebody, which is admin, at a desk.

    A function rather than a FastAPI dependency because the create happens
    inside ``RiderService.get_or_create`` (a rider row appears the first time
    they open the app), and a route-level guard there would refuse an existing
    rider's own profile read.
    """
    plan = await _plan(session)
    if plan is None or plan.max_active_riders is None:
        return
    found = await session.execute(
        select(func.count(User.id)).where(User.role == UserRole.RIDER)
    )
    current = int(found.scalar_one())
    if current >= plan.max_active_riders:
        raise PaymentRequiredError(
            f"Your plan covers {plan.max_active_riders} riders and you have "
            f"{current}. Upgrade to add another.",
            details={
                "resource": "active_riders",
                "limit": plan.max_active_riders,
                "current": current,
            },
        )
