"""service regions, rider hourly pay + shifts, and onboarding flags

Revision ID: 0015_regions_hourly_onboarding
Revises: 0014_developer_accounts
Create Date: 2026-08-03

Adds:
  * ``regions`` — service areas riders sign up to, each with a rider cap.
  * ``riders.region_id`` / ``riders.pay_mode`` / ``riders.hourly_rate``.
  * ``rider_shifts`` — hourly clock-in/out spans for launch riders.
  * ``users`` walkthrough flags (sender/rider coach marks + first-ride flag).

Seeds a starter set of Ghana service regions (rider_cap NULL ⇒ the platform
default from config applies).
"""
import uuid
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_regions_hourly_onboarding"
down_revision: str | None = "0014_developer_accounts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

rider_pay_mode = sa.Enum("hourly", "per_delivery", name="rider_pay_mode")

_SEED_REGIONS = [
    ("Greater Accra", "greater-accra"),
    ("Kumasi", "kumasi"),
    ("Takoradi", "takoradi"),
    ("Cape Coast", "cape-coast"),
    ("Tamale", "tamale"),
]


def upgrade() -> None:
    # --- regions ----------------------------------------------------------
    regions = op.create_table(
        "regions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=60), nullable=False),
        sa.Column("rider_cap", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_regions_slug", "regions", ["slug"], unique=True)

    op.bulk_insert(
        regions,
        [
            {"id": uuid.uuid4(), "name": name, "slug": slug, "rider_cap": None, "is_active": True}
            for name, slug in _SEED_REGIONS
        ],
    )

    # --- riders: region + pay mode ---------------------------------------
    rider_pay_mode.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "riders",
        sa.Column(
            "region_id",
            sa.Uuid(),
            sa.ForeignKey("regions.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_riders_region_id", "riders", ["region_id"])
    op.add_column(
        "riders",
        sa.Column("pay_mode", rider_pay_mode, nullable=False, server_default="per_delivery"),
    )
    op.add_column("riders", sa.Column("hourly_rate", sa.Float(), nullable=True))

    # --- rider_shifts -----------------------------------------------------
    op.create_table(
        "rider_shifts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hourly_rate", sa.Float(), nullable=False),
        sa.Column("earnings", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_rider_shifts_user_id", "rider_shifts", ["user_id"])

    # --- users: onboarding flags -----------------------------------------
    for column in (
        "sender_walkthrough_seen",
        "rider_cashout_walkthrough_seen",
        "rider_first_ride_celebrated",
    ):
        op.add_column(
            "users",
            sa.Column(column, sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    for column in (
        "rider_first_ride_celebrated",
        "rider_cashout_walkthrough_seen",
        "sender_walkthrough_seen",
    ):
        op.drop_column("users", column)

    op.drop_index("ix_rider_shifts_user_id", table_name="rider_shifts")
    op.drop_table("rider_shifts")

    op.drop_column("riders", "hourly_rate")
    op.drop_column("riders", "pay_mode")
    op.drop_index("ix_riders_region_id", table_name="riders")
    op.drop_column("riders", "region_id")
    rider_pay_mode.drop(op.get_bind(), checkfirst=True)

    op.drop_index("ix_regions_slug", table_name="regions")
    op.drop_table("regions")
