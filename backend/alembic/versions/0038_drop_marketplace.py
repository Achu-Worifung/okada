"""drop the consumer marketplace and rider payouts

Revision ID: 0038_drop_marketplace
Revises: 0037_waitlist_loc_categories
Create Date: 2026-09-02

The first migration of the Fleet OS pivot, and the one that makes the rest
cheap. Two groups of tables go.

**The marketplace** (stores, catalog, orders, reviews, sellers, waitlist). We
stop being a two-sided consumer marketplace and become the software a licensed
Ghanaian fleet runs on, so none of it has a place in the product. Dropping it
here rather than parking it behind a flag takes the multi-tenancy migration that
follows from 40 tables down to 24 — the reason this runs first.

**Rider payouts.** ``payouts`` moved money out of *our* Paystack balance into a
rider's Mobile Money wallet. That is the single most licence-triggering thing in
the repository: it is what made us the rider's payer and therefore, in substance,
the courier. Earnings become a report the fleet reads and settles from its own
payroll; we never hold a rider's wages.

Nothing here is recoverable from the database afterwards, and it is not meant to
be — ``master`` carries the full history of every file and table removed, which
is the record if this direction is ever reversed.

The two ``order_id`` columns are dropped first: ``notifications`` and
``payments`` both point at ``orders``, and Postgres will not drop a table that
is still referenced. ``payments`` itself stays. It is parked behind
``FEATURE_PLATFORM_PAYMENTS`` (off by default) rather than dropped, because a
cash amount collected at the door is a bookkeeping fact the fleet needs, and
because historical payment rows are worth keeping even though we will not write
new ones.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0038_drop_marketplace"
down_revision: str | Sequence[str] | None = "0037_waitlist_loc_categories"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Leaves first: every table is dropped before anything it points at. This order
# is a topological sort of the *live* foreign-key graph read out of
# ``pg_constraint``, not a guess from the models — ``order_items`` referencing
# ``store_item_variants`` is the edge that reading the models misses.
_TABLES_IN_DROP_ORDER = (
    "order_events",
    "order_items",
    "payouts",
    "store_attribute_group_members",
    "store_attribute_groups",
    "store_attributes",
    "store_hours",
    "store_item_images",
    "store_item_variants",
    "store_reviews",
    "waitlist_entries",
    "orders",
    "store_item_image_sets",
    "store_items",
    "stores",
    "seller_accounts",
)

# Enum types these tables owned. Dropped after the tables, because a type with a
# column still using it will not drop. Note what is *not* here: ``payment_method``,
# ``payment_status`` and ``momo_provider`` are still used by the parked payments
# module, and ``email_audience`` keeps its now-unused "seller" label — narrowing
# a Postgres enum means rewriting every dependent column for no benefit.
#
# ``order_status``, ``review_status`` and ``store_category`` were created
# implicitly by ``sa.Enum`` inside ``create_table``, so dropping the table leaves
# the type behind. They are easy to miss and show up as orphans in ``pg_type``.
_ENUMS = (
    "payout_status",
    "attribute_type",
    "waitlist_role",
    "order_status",
    "review_status",
    "store_category",
)


def upgrade() -> None:
    op.drop_column("notifications", "order_id")
    op.drop_column("payments", "order_id")

    for table in _TABLES_IN_DROP_ORDER:
        op.drop_table(table)

    for enum in _ENUMS:
        op.execute(sa.text(f"DROP TYPE IF EXISTS {enum}"))


def downgrade() -> None:
    """Deliberately not implemented.

    Recreating sixteen tables and their data from nothing would be a fiction:
    the rows are gone, and a schema without them does not restore the
    marketplace. Recovering this means checking out the commit before the pivot,
    which is what ``master`` is for.
    """
    raise NotImplementedError(
        "0038 is one-way. Restore from a pre-pivot backup or check out master."
    )
