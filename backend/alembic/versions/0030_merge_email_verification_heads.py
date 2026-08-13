"""merge the email-verification and marketplace heads

Revision ID: 0030_merge_ev_heads
Revises: 0026_email_verification, 0029_seller_store_suspension
Create Date: 2026-08-12

Two chains branched off ``0025_stores_orders`` in parallel branches:

* ``0026_email_verification`` — portal address confirmation.
* ``0026_store_images_categories`` → ``0027_seller_phone_order_notify`` →
  ``0028_store_reviews`` → ``0029_seller_store_suspension`` — the marketplace
  images/reviews/admin work.

Merging the code left the revision graph with two heads, so ``alembic upgrade
head`` refuses to run at all:

    Multiple head revisions are present for given argument 'head'

Same shape as ``0023_merge_0022_heads``, and the same remedy: a revision with
both as down-revisions and no schema change of its own. None is wanted here —
the branches add disjoint columns. Both extend ``seller_accounts``, but with
different columns (``email_verified_at`` vs. ``phone`` and ``is_suspended``), so
they compose cleanly and only the graph needs repairing.

Keep revision ids short. ``alembic_version.version_num`` is VARCHAR(32), and a
longer id fails on the way *out* of the migration — after the schema change has
been applied but before the version row can record it — with
``value too long for type character varying(32)``. Hence
``0030_merge_ev_heads`` rather than spelling out both branch names.
"""
from collections.abc import Sequence

revision: str = "0030_merge_ev_heads"
down_revision: str | Sequence[str] | None = (
    "0026_email_verification",
    "0029_seller_store_suspension",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Nothing to do — this revision exists to rejoin the two branches."""


def downgrade() -> None:
    """Nothing to undo; splitting the graph again is not a useful operation."""
