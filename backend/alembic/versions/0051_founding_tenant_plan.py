"""put the founding fleet on the top tier

Revision ID: 0051_founding_tenant_plan
Revises: 0050_billing
Create Date: 2026-09-03

``0039`` seeded the founding tenant with no plan, which was right when plans
entitled nothing. Now that they gate features it is wrong in a specific way:
entitlements fail **closed** — a tenant with no plan gets no paid feature, which
is the safe direction — so a planless founding tenant would silently lose
capabilities the existing deployment already has, masked calling among them.

Every pre-pivot row was backfilled onto this fleet, so it is the product as it
already ran. Pro Max is what that is. Its ``TRIAL`` status is untouched: it has
still never been invoiced, and saying otherwise would be a small lie about our
own billing state.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0051_founding_tenant_plan"
down_revision: str | Sequence[str] | None = "0050_billing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TENANT_ID = "00000000-0000-0000-0000-000000000010"
_PRO_MAX_ID = "00000000-0000-0000-0000-0000000001a4"


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE tenants SET plan_id = :plan WHERE id = :tenant "
            "AND plan_id IS NULL"
        ).bindparams(plan=_PRO_MAX_ID, tenant=_TENANT_ID)
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE tenants SET plan_id = NULL WHERE id = :tenant AND plan_id = :plan"
        ).bindparams(plan=_PRO_MAX_ID, tenant=_TENANT_ID)
    )
