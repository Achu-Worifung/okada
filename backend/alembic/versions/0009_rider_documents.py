"""rider_documents table (rider verification)

Revision ID: 0009_rider_documents
Revises: 0008_notifications
Create Date: 2026-07-22

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_rider_documents"
down_revision: str | None = "0008_notifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DOCUMENT_TYPE = sa.Enum(
    "ghana_card", "license", "insurance", "selfie", name="document_type"
)
_DOCUMENT_STATUS = sa.Enum(
    "pending", "approved", "rejected", name="document_status"
)


def upgrade() -> None:
    # Both enums are created implicitly by create_table below: alembic invokes
    # the table's before_create hook with checkfirst=False, so creating them
    # here first would make that hook fail with DuplicateObject.
    op.create_table(
        "rider_documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("type", _DOCUMENT_TYPE, nullable=False),
        sa.Column("file_path", sa.String(length=255), nullable=False),
        sa.Column(
            "status",
            _DOCUMENT_STATUS,
            nullable=False,
            server_default="pending",
        ),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "type", name="uq_rider_documents_user_type"),
    )
    op.create_index("ix_rider_documents_user_id", "rider_documents", ["user_id"])


def downgrade() -> None:
    op.drop_table("rider_documents")
    bind = op.get_bind()
    _DOCUMENT_STATUS.drop(bind, checkfirst=True)
    _DOCUMENT_TYPE.drop(bind, checkfirst=True)
