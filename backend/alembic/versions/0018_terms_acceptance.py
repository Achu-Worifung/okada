"""record Terms of Service acceptance on users

Revision ID: 0018_terms_acceptance
Revises: 0017_platform_settings_expansion
Create Date: 2026-08-05

Adds ``users.terms_accepted_version`` and ``users.terms_accepted_at`` — the
audit trail behind the sign-up consent gate. The app makes a user read and
accept a specific version of the Terms of Service before they can finish
signing up, and posts that version here so there is a stamped record of who
agreed to what, and when.

Both columns are nullable: NULL means the user has never accepted (existing
accounts included, so they are re-prompted at their next sign-in — which is the
point, since the terms materially changed with this release).
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018_terms_acceptance"
down_revision: str | None = "0017_platform_settings_expansion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("terms_accepted_version", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column(
            "terms_accepted_at", sa.DateTime(timezone=True), nullable=True
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "terms_accepted_at")
    op.drop_column("users", "terms_accepted_version")
