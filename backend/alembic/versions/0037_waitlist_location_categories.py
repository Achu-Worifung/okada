"""waitlist location + seller categories

Revision ID: 0037_waitlist_location_categories
Revises: 0036_demand_cells
Create Date: 2026-08-17

Two more things the "Reserve your spot" form now collects:

* ``waitlist_entries.location`` — the free-text area a signup will be buying,
  selling or riding in. Nullable: it is a planning signal, not required, and
  every existing row predates the field.
* ``waitlist_entries.categories`` — the marketplace categories a *seller* signs
  up to stock, as a JSON array of the ``store_category`` values. Not null with
  an empty-list default, because a buyer or rider legitimately has none.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0037_waitlist_location_categories"
down_revision: str | Sequence[str] | None = "0036_demand_cells"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "waitlist_entries",
        sa.Column("location", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "waitlist_entries",
        sa.Column(
            "categories", sa.JSON(), nullable=False, server_default="[]"
        ),
    )


def downgrade() -> None:
    op.drop_column("waitlist_entries", "categories")
    op.drop_column("waitlist_entries", "location")
