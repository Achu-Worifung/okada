"""operator-tunable platform settings + change audit

Revision ID: 0017_platform_settings_expansion
Revises: 0016_announcement_log
Create Date: 2026-08-03

Widens ``platform_settings`` from the launch hourly-pay switch to the whole
operational policy surface — pricing, dispatch tuning, location-search scope,
rider limits and rider verification — so an operator changes them from the admin
console instead of editing ``.env`` and redeploying.

Server defaults match the config defaults, so the single existing row upgrades in
place and a deployment that never touches the console behaves exactly as before.
The environment still seeds a *fresh* row (see ``platform/repository.py``); it no
longer has any effect once the row exists.

``platform_settings_audit`` records every field an operator changes. These knobs
move money and relax safety limits with no commit behind them, so the log is the
only account of how the platform came to be configured the way it is.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017_platform_settings_expansion"
down_revision: str | None = "0016_announcement_log"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (column, type, server default) — defaults mirror app.core.config.Settings.
_COLUMNS: list[tuple[str, sa.types.TypeEngine, str | None]] = [
    # Maps / location search. Search is worldwide by default ("" country), which
    # is what lets the app be used and tested outside the launch market.
    ("maps_live", sa.Boolean(), sa.false()),
    ("maps_country_code", sa.String(length=2), "''"),
    ("maps_bias_lat", sa.Float(), None),
    ("maps_bias_lng", sa.Float(), None),
    # Pricing (GH₵)
    ("pricing_base_fare", sa.Float(), "10"),
    ("pricing_per_km", sa.Float(), "1.94"),
    ("pricing_service_fee", sa.Float(), "2"),
    ("pricing_min_fare", sa.Float(), "12"),
    # Delivery constraints
    ("max_delivery_distance_km", sa.Float(), "30"),
    # Riders
    ("max_shift_hours", sa.Float(), "8"),
    ("default_region_rider_cap", sa.Integer(), "50"),
    # Dispatch tuning
    ("dispatch_offer_timeout_s", sa.Integer(), "20"),
    ("dispatch_offer_grace_s", sa.Integer(), "30"),
    ("dispatch_radius_km", sa.Float(), "2"),
    ("dispatch_radius_max_km", sa.Float(), "8"),
    ("dispatch_radius_step_km", sa.Float(), "2"),
    ("dispatch_retry_backoff_s", sa.Integer(), "8"),
    ("dispatch_deadline_s", sa.Integer(), "180"),
    ("rider_presence_ttl_s", sa.Integer(), "15"),
    # Verification. Production enforces this regardless — see
    # ``Settings.verification_enforced``.
    ("require_rider_verification", sa.Boolean(), sa.true()),
    # Outbound partner webhooks. The retry *count* deliberately stays in config:
    # Celery binds it as a decorator argument at import.
    ("webhook_timeout_s", sa.Float(), "10"),
]


def upgrade() -> None:
    for name, type_, default in _COLUMNS:
        op.add_column(
            "platform_settings",
            sa.Column(
                name,
                type_,
                # Only the search-bias pair is nullable — there, NULL is the
                # real value "no geographic preference".
                nullable=default is None,
                server_default=default,
            ),
        )

    op.create_table(
        "platform_settings_audit",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("field", sa.String(length=64), nullable=False),
        sa.Column("old_value", sa.String(length=64), nullable=False),
        sa.Column("new_value", sa.String(length=64), nullable=False),
        # A fingerprint of the admin key used, not a person — the console
        # authenticates with one shared secret today.
        sa.Column(
            "actor", sa.String(length=32), nullable=False, server_default="unknown"
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    # The log is always read newest-first.
    op.create_index(
        "ix_platform_settings_audit_created_at",
        "platform_settings_audit",
        [sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_platform_settings_audit_created_at", table_name="platform_settings_audit"
    )
    op.drop_table("platform_settings_audit")
    for name, _type, _default in reversed(_COLUMNS):
        op.drop_column("platform_settings", name)
