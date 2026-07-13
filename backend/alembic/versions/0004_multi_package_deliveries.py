"""multi-package deliveries — packages table, drop single-item columns from deliveries

A delivery is now a trip (one pickup, one rider) that can carry several
packages, each with its own drop-off and independently tracked status. This
migration introduces the ``packages`` table, backfills one package per
existing delivery from its old single-item columns, then drops those columns.

Revision ID: 0004_multi_package_deliveries
Revises: 0003_device_tokens
Create Date: 2026-07-13

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_multi_package_deliveries"
down_revision: str | None = "0003_device_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

package_size = sa.Enum("small", "medium", "large", name="package_size", create_type=False)
package_status = sa.Enum("pending", "in_transit", "delivered", name="package_status")


def upgrade() -> None:
    package_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "packages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "delivery_id",
            sa.Uuid(),
            sa.ForeignKey("deliveries.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("tracking_code", sa.String(length=20), nullable=False, unique=True),
        sa.Column("dropoff_address", sa.String(length=255), nullable=False),
        sa.Column("dropoff_lat", sa.Float(), nullable=False),
        sa.Column("dropoff_lng", sa.Float(), nullable=False),
        sa.Column("package_size", package_size, nullable=False),
        sa.Column("package_description", sa.Text(), nullable=True),
        sa.Column("recipient_name", sa.String(length=120), nullable=False),
        sa.Column("recipient_phone", sa.String(length=20), nullable=False),
        sa.Column("fare", sa.Float(), nullable=False),
        sa.Column("distance_km", sa.Float(), nullable=False),
        sa.Column("status", package_status, nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_packages_delivery_id", "packages", ["delivery_id"])

    # Backfill: every existing delivery becomes a single-package trip.
    op.execute(
        """
        INSERT INTO packages (
            id, delivery_id, sequence, tracking_code,
            dropoff_address, dropoff_lat, dropoff_lng,
            package_size, package_description, recipient_name, recipient_phone,
            fare, distance_km, status, delivered_at
        )
        SELECT
            gen_random_uuid(), d.id, 0,
            'PKG-' || upper(substr(md5(d.id::text || 'seed'), 1, 6)),
            d.dropoff_address, d.dropoff_lat, d.dropoff_lng,
            d.package_size, d.package_description, d.recipient_name, d.recipient_phone,
            d.total_fare, d.distance_km,
            CASE
                WHEN d.status IN ('picked_up', 'in_transit') THEN 'in_transit'
                WHEN d.status = 'delivered' THEN 'delivered'
                ELSE 'pending'
            END::package_status,
            CASE WHEN d.status = 'delivered' THEN d.updated_at ELSE NULL END
        FROM deliveries d
        """
    )

    op.drop_column("deliveries", "dropoff_address")
    op.drop_column("deliveries", "dropoff_lat")
    op.drop_column("deliveries", "dropoff_lng")
    op.drop_column("deliveries", "package_size")
    op.drop_column("deliveries", "package_description")
    op.drop_column("deliveries", "recipient_name")
    op.drop_column("deliveries", "recipient_phone")


def downgrade() -> None:
    op.add_column("deliveries", sa.Column("dropoff_address", sa.String(length=255), nullable=True))
    op.add_column("deliveries", sa.Column("dropoff_lat", sa.Float(), nullable=True))
    op.add_column("deliveries", sa.Column("dropoff_lng", sa.Float(), nullable=True))
    op.add_column("deliveries", sa.Column("package_size", package_size, nullable=True))
    op.add_column("deliveries", sa.Column("package_description", sa.Text(), nullable=True))
    op.add_column("deliveries", sa.Column("recipient_name", sa.String(length=120), nullable=True))
    op.add_column("deliveries", sa.Column("recipient_phone", sa.String(length=20), nullable=True))

    op.execute(
        """
        UPDATE deliveries d SET
            dropoff_address = p.dropoff_address,
            dropoff_lat = p.dropoff_lat,
            dropoff_lng = p.dropoff_lng,
            package_size = p.package_size,
            package_description = p.package_description,
            recipient_name = p.recipient_name,
            recipient_phone = p.recipient_phone
        FROM packages p
        WHERE p.delivery_id = d.id AND p.sequence = 0
        """
    )

    op.alter_column("deliveries", "dropoff_address", nullable=False)
    op.alter_column("deliveries", "dropoff_lat", nullable=False)
    op.alter_column("deliveries", "dropoff_lng", nullable=False)
    op.alter_column("deliveries", "package_size", nullable=False)
    op.alter_column("deliveries", "recipient_name", nullable=False)
    op.alter_column("deliveries", "recipient_phone", nullable=False)

    op.drop_table("packages")
    package_status.drop(op.get_bind(), checkfirst=True)
