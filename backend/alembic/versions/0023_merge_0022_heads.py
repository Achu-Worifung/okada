"""merge the two 0022 heads

Revision ID: 0023_merge_0022_heads
Revises: 0022_dispute_enums, 0022_pricing_quote_ttl
Create Date: 2026-08-07

Two 0022 migrations landed on master independently — ``0022_dispute_enums`` and
``0022_pricing_quote_ttl``, each branching off ``0021_inactive_rider_waitlist``
— leaving the history with two heads. ``alembic upgrade head`` then refuses to
run at all:

    Multiple head revisions are present for given argument 'head'

which takes production down on the next deploy, because the API applies
migrations as it boots and cannot serve without them. Same shape as
``0019_rider_moderation_log``, which merged the two 0018 heads.

This revision has both as down-revisions and does nothing else. There is no
schema change here and none is wanted: the two branches touch unrelated tables
(``rider_disputes`` and ``platform_settings``), so they compose cleanly and only
the graph needs repairing.

Keep revision ids short. ``alembic_version.version_num`` is VARCHAR(32), and a
longer id fails on the way *out* of the migration — after the schema change has
been applied but before the version row can record it — with
``value too long for type character varying(32)``.

This is what two long-lived branches cost. Migrations are the one part of the
codebase where merging cleanly is not enough: the revision graph is global
state, so two branches numbering from the same parent always collide, however
tidy each is on its own.
"""
from collections.abc import Sequence

revision: str = "0023_merge_0022_heads"
down_revision: str | Sequence[str] | None = (
    "0022_dispute_enums",
    "0022_pricing_quote_ttl",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Nothing to do — this revision exists to rejoin the two branches."""


def downgrade() -> None:
    """Nothing to undo; splitting the graph again is not a useful operation."""
