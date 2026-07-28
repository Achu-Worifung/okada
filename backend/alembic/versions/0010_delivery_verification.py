"""delivery verification (OTP / proof photo)

Revision ID: 0010_delivery_verification
Revises: 0009_rider_documents
Create Date: 2026-07-22

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_delivery_verification"
down_revision: str | None = "0009_rider_documents"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_VERIFICATION_METHOD = sa.Enum("none", "otp", "photo", name="verification_method")


def upgrade() -> None:
    bind = op.get_bind()
    _VERIFICATION_METHOD.create(bind, checkfirst=True)

    op.add_column(
        "deliveries",
        sa.Column(
            "verification_method",
            _VERIFICATION_METHOD,
            nullable=False,
            server_default="none",
        ),
    )
    op.add_column(
        "deliveries", sa.Column("verification_code", sa.String(length=8), nullable=True)
    )
    op.add_column(
        "deliveries",
        sa.Column("proof_photo_path", sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("deliveries", "proof_photo_path")
    op.drop_column("deliveries", "verification_code")
    op.drop_column("deliveries", "verification_method")
    _VERIFICATION_METHOD.drop(op.get_bind(), checkfirst=True)
