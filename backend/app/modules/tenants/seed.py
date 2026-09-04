"""The rows a fresh deployment cannot function without.

Two callers share this: the ``0039`` migration, which seeds a real database,
and the test fixtures, which build their schema with ``create_all`` and never
run a migration. Keeping the values in one place is what stops those two worlds
from drifting into a difference nobody notices until a test passes that should
not have.

**Every price here is a placeholder.** They are shaped correctly — GHS minor
units, VAT-inclusive, four tiers whose paid features are exactly the ones that
cost us money per use — but the numbers must be re-derived against signed
aggregator rates before anybody is quoted. The pivot's original prices lost
money on every dispatch, and the lesson is that a price nobody re-derives is a
price that stays wrong.
"""
from __future__ import annotations

import uuid
from typing import Any

from app.core.tenancy import DEFAULT_TENANT_ID, DEFAULT_TENANT_SLUG

# Fixed ids so seeding is idempotent and a tenant's plan can be named without a
# lookup, in a migration or a fixture alike.
PLAN_IDS: dict[str, uuid.UUID] = {
    "starter": uuid.UUID("00000000-0000-0000-0000-0000000001a1"),
    "growth": uuid.UUID("00000000-0000-0000-0000-0000000001a2"),
    "pro": uuid.UUID("00000000-0000-0000-0000-0000000001a3"),
    "pro_max": uuid.UUID("00000000-0000-0000-0000-0000000001a4"),
}


def seed_plans() -> list[dict[str, Any]]:
    """The four tiers, as plain column dicts.

    Dicts rather than ORM instances because the migration inserts them through
    Alembic's bulk insert, which knows nothing about the models — and a
    migration that imports a model is a migration that breaks the day the model
    changes.
    """
    return [
        {
            "id": PLAN_IDS["starter"],
            "name": "Starter",
            "tier": "starter",
            "price_minor": 60_000,  # GH₵600
            "currency": "GHS",
            "billing_interval": "monthly",
            "included_dispatches": 1_000,
            "overage_per_dispatch_minor": 15,
            "max_active_riders": 10,
            "max_console_seats": 2,
            # Starter is cheap because the fleet brings its own SMS and maps
            # credentials and takes the free Photon/OSRM geocoding path. That
            # is the deal, and the console says so plainly.
            "feature_api_access": False,
            "feature_masked_calls": False,
            "feature_whatsapp": False,
            "feature_managed_sms": False,
            "feature_premium_geocoding": False,
            "feature_analytics": False,
        },
        {
            "id": PLAN_IDS["growth"],
            "name": "Growth",
            "tier": "growth",
            "price_minor": 150_000,  # GH₵1,500
            "currency": "GHS",
            "billing_interval": "monthly",
            "included_dispatches": 5_000,
            "overage_per_dispatch_minor": 10,
            "max_active_riders": 40,
            "max_console_seats": 5,
            "feature_api_access": True,
            "feature_masked_calls": False,
            "feature_whatsapp": False,
            "feature_managed_sms": True,
            "feature_premium_geocoding": False,
            "feature_analytics": False,
        },
        {
            "id": PLAN_IDS["pro"],
            "name": "Pro",
            "tier": "pro",
            "price_minor": 400_000,  # GH₵4,000
            "currency": "GHS",
            "billing_interval": "monthly",
            "included_dispatches": 20_000,
            "overage_per_dispatch_minor": 8,
            "max_active_riders": 120,
            "max_console_seats": 15,
            # Everything switched on here costs real money per use — call
            # minutes, WhatsApp templates, Google geocodes — which is why it
            # sits behind the price rather than in the base product.
            "feature_api_access": True,
            "feature_masked_calls": True,
            "feature_whatsapp": True,
            "feature_managed_sms": True,
            "feature_premium_geocoding": True,
            "feature_analytics": True,
        },
        {
            "id": PLAN_IDS["pro_max"],
            "name": "Pro Max",
            "tier": "pro_max",
            "price_minor": 900_000,  # GH₵9,000
            "currency": "GHS",
            "billing_interval": "monthly",
            "included_dispatches": 60_000,
            "overage_per_dispatch_minor": 6,
            "max_active_riders": None,  # unlimited
            "max_console_seats": None,
            "feature_api_access": True,
            "feature_masked_calls": True,
            "feature_whatsapp": True,
            "feature_managed_sms": True,
            "feature_premium_geocoding": True,
            "feature_analytics": True,
        },
    ]


def seed_default_tenant() -> dict[str, Any]:
    """The fleet every pre-pivot row is backfilled onto.

    ``TRIAL`` rather than ``ACTIVE``: this tenant is the existing deployment,
    which has never been invoiced, and marking it active would be the first of
    many small lies about our own billing state.

    On **Pro Max**, though, and that is not a contradiction. Every pre-pivot row
    was backfilled onto this fleet, so it is the product as it already ran —
    masked calling included — and entitlements deliberately fail *closed*: a
    tenant with no plan gets no paid feature. Leaving this one planless would
    switch off capabilities the existing deployment already has.
    """
    return {
        "id": DEFAULT_TENANT_ID,
        "name": "OkadaDrop",
        "slug": DEFAULT_TENANT_SLUG,
        "legal_name": None,
        "country_code": "GH",
        "currency": "GHS",
        "timezone": "Africa/Accra",
        "status": "trial",
        "plan_id": PLAN_IDS["pro_max"],
        "billing_mode": "direct",
        "sms_sender_id_status": "none",
    }
