"""store banner + item/store categories

Revision ID: 0026_store_images_categories
Revises: 0025_stores_orders
Create Date: 2026-08-12

Widens the store profile toward a browsable marketplace:

* ``stores.banner_path`` — a wide cover image key (the logo is a small avatar;
  the banner heads the store screen), stored the same backend-agnostic way as
  ``logo_path``.
* ``store_category`` enum + ``stores.category`` / ``store_items.category`` — the
  fixed taxonomy browse filters and same-category recommendations key off.
  Nullable so existing stores/items keep working until a seller files them.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0026_store_images_categories"
down_revision: str | Sequence[str] | None = "0025_stores_orders"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_store_category_ddl = sa.Enum(
    "restaurant",
    "grocery",
    "pharmacy",
    "electronics",
    "fashion",
    "home",
    "other",
    name="store_category",
)
store_category = postgresql.ENUM(
    "restaurant",
    "grocery",
    "pharmacy",
    "electronics",
    "fashion",
    "home",
    "other",
    name="store_category",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    _store_category_ddl.create(bind, checkfirst=True)

    op.add_column("stores", sa.Column("banner_path", sa.String(length=255), nullable=True))
    op.add_column("stores", sa.Column("category", store_category, nullable=True))
    op.add_column(
        "store_items", sa.Column("category", store_category, nullable=True)
    )


def downgrade() -> None:
    op.drop_column("store_items", "category")
    op.drop_column("stores", "category")
    op.drop_column("stores", "banner_path")
    _store_category_ddl.drop(op.get_bind(), checkfirst=True)
