"""catalog attributes, groups, image sets and item variants

Revision ID: 0031_catalog_variants
Revises: 0030_merge_ev_heads
Create Date: 2026-08-12

Turns the flat catalog into an attribute-driven one, the way the seller
dashboard's item editor works:

* ``store_attributes`` — a store's reusable option sets ("Size", "Colour") and
  the values each offers.
* ``store_attribute_groups`` (+ ``…_members``) — named bundles of attributes, so
  picking "Apparel" ticks Size and Colour together in the editor.
* ``store_item_image_sets`` / ``store_item_images`` — photos grouped into sets so
  one set of shots can cover every size of the same colour.
* ``store_item_variants`` — one row per ticked combination, each with its own
  SKU, price and stock.

Nothing here is required. An item with no variants is exactly the item this
schema had before, so every existing row keeps working untouched: the two new
``store_items`` columns are an empty selection and a low-stock threshold.

Keep revision ids short — ``alembic_version.version_num`` is VARCHAR(32).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0031_catalog_variants"
down_revision: str | Sequence[str] | None = "0030_merge_ev_heads"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_attribute_type_ddl = sa.Enum("select", "color", "text", name="attribute_type")
attribute_type = postgresql.ENUM(
    "select", "color", "text", name="attribute_type", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    _attribute_type_ddl.create(bind, checkfirst=True)

    op.create_table(
        "store_attributes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "store_id",
            sa.Uuid(),
            sa.ForeignKey("stores.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column(
            "type", attribute_type, nullable=False, server_default="select"
        ),
        sa.Column("options", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("store_id", "name", name="uq_store_attr_name"),
    )
    op.create_index(
        "ix_store_attributes_store_id", "store_attributes", ["store_id"]
    )

    op.create_table(
        "store_attribute_groups",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "store_id",
            sa.Uuid(),
            sa.ForeignKey("stores.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("store_id", "name", name="uq_store_attr_group_name"),
    )
    op.create_index(
        "ix_store_attribute_groups_store_id",
        "store_attribute_groups",
        ["store_id"],
    )

    op.create_table(
        "store_attribute_group_members",
        sa.Column(
            "group_id",
            sa.Uuid(),
            sa.ForeignKey("store_attribute_groups.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "attribute_id",
            sa.Uuid(),
            sa.ForeignKey("store_attributes.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )

    op.create_table(
        "store_item_image_sets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "item_id",
            sa.Uuid(),
            sa.ForeignKey("store_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(length=60), nullable=False, server_default=""),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_store_item_image_sets_item_id", "store_item_image_sets", ["item_id"]
    )

    op.create_table(
        "store_item_images",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "set_id",
            sa.Uuid(),
            sa.ForeignKey("store_item_image_sets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("path", sa.String(length=255), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_store_item_images_set_id", "store_item_images", ["set_id"])

    op.create_table(
        "store_item_variants",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "item_id",
            sa.Uuid(),
            sa.ForeignKey("store_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sku", sa.String(length=80), nullable=False),
        sa.Column("option_values", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("price", sa.Float(), nullable=False),
        # Nullable: null means "not counted", which is not the same as 0 left.
        sa.Column("stock", sa.Integer(), nullable=True),
        sa.Column(
            "is_active", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "image_set_id",
            sa.Uuid(),
            sa.ForeignKey("store_item_image_sets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("item_id", "sku", name="uq_item_variant_sku"),
    )
    op.create_index(
        "ix_store_item_variants_item_id", "store_item_variants", ["item_id"]
    )

    op.add_column(
        "store_items",
        sa.Column(
            "attribute_selection", sa.JSON(), nullable=False, server_default="[]"
        ),
    )
    op.add_column(
        "store_items",
        sa.Column(
            "low_stock_at", sa.Integer(), nullable=False, server_default="5"
        ),
    )


def downgrade() -> None:
    op.drop_column("store_items", "low_stock_at")
    op.drop_column("store_items", "attribute_selection")

    op.drop_index("ix_store_item_variants_item_id", table_name="store_item_variants")
    op.drop_table("store_item_variants")
    op.drop_index("ix_store_item_images_set_id", table_name="store_item_images")
    op.drop_table("store_item_images")
    op.drop_index(
        "ix_store_item_image_sets_item_id", table_name="store_item_image_sets"
    )
    op.drop_table("store_item_image_sets")
    op.drop_table("store_attribute_group_members")
    op.drop_index(
        "ix_store_attribute_groups_store_id", table_name="store_attribute_groups"
    )
    op.drop_table("store_attribute_groups")
    op.drop_index("ix_store_attributes_store_id", table_name="store_attributes")
    op.drop_table("store_attributes")

    _attribute_type_ddl.drop(op.get_bind(), checkfirst=True)
