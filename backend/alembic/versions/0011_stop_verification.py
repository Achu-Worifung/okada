"""per-stop verification (OTP code / proof photo on waypoints)

Revision ID: 0011_stop_verification
Revises: 0010_delivery_verification
Create Date: 2026-07-22

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_stop_verification"
down_revision: str | None = "0010_delivery_verification"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "delivery_stops",
        sa.Column("verification_code", sa.String(length=8), nullable=True),
    )
    op.add_column(
        "delivery_stops",
        sa.Column("proof_photo_path", sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("delivery_stops", "proof_photo_path")
    op.drop_column("delivery_stops", "verification_code")
