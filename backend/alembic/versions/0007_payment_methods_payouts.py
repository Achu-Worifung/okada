"""payment_methods (saved MoMo accounts) + payouts (rider withdrawals)

Revision ID: 0007_payment_methods_payouts
Revises: 0006_delivery_order_group
Create Date: 2026-07-21

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_payment_methods_payouts"
down_revision: str | None = "0006_delivery_order_group"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

momo_provider = sa.Enum("mtn", "vodafone", "airteltigo", name="momo_provider")
payout_status = sa.Enum("pending", "success", "failed", name="payout_status")


def upgrade() -> None:
    op.create_table(
        "payment_methods",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", momo_provider, nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("account_name", sa.String(length=120), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("paystack_recipient_code", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_payment_methods_user_id", "payment_methods", ["user_id"])

    op.create_table(
        "payouts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "payment_method_id",
            sa.Uuid(),
            sa.ForeignKey("payment_methods.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("status", payout_status, nullable=False, server_default="pending"),
        sa.Column("provider_ref", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_payouts_user_id", "payouts", ["user_id"])
    op.create_index("ix_payouts_provider_ref", "payouts", ["provider_ref"])


def downgrade() -> None:
    op.drop_table("payouts")
    op.drop_table("payment_methods")
    for enum in (payout_status, momo_provider):
        enum.drop(op.get_bind(), checkfirst=True)
