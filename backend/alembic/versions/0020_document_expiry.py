"""rider document expiry + reminder bookkeeping

Revision ID: 0020_document_expiry
Revises: 0019_rider_moderation_log
Create Date: 2026-08-06

Adds ``expires_at`` to ``rider_documents`` (when a licence / insurance / ID
stops being valid; NULL for documents that don't expire or aren't dated yet) and
``expiry_reminded_at`` — when the reminder job last notified the rider about this
document, so it doesn't re-notify every day. Both nullable; existing rows read
as "no expiry set / never reminded".
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0020_document_expiry"
down_revision: str | None = "0019_rider_moderation_log"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "rider_documents",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "rider_documents",
        sa.Column("expiry_reminded_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("rider_documents", "expiry_reminded_at")
    op.drop_column("rider_documents", "expires_at")
