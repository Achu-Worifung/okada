"""a fleet's own provider credentials, encrypted at rest

Revision ID: 0048_provider_credentials
Revises: 0047_shift_paid_at
Create Date: 2026-09-03

The cheap tier is cheap because the fleet brings its own SMS aggregator and maps
accounts (§3.4 of the pivot plan). That is an honest trade — their cost, their
account — but it means this database starts holding *other companies'* API keys,
and those are not ours to keep in the clear.

So the three credential columns store Fernet ciphertext (app/core/secrets.py),
never plaintext. A dump of ``tenant_settings`` is then a column of unusable
blobs rather than a working set of provider logins for a dozen Ghanaian
couriers.

Empty string, not NULL, for "not configured" — matching the columns already on
this table, and keeping every read a plain truthiness check rather than a
three-way one.

No backfill and no data migration: nobody has configured anything yet, and there
is no plaintext anywhere to convert.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0048_provider_credentials"
down_revision: str | Sequence[str] | None = "0047_shift_paid_at"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Text rather than String(n): a Fernet token is base64 and grows with the
# plaintext, and guessing a ceiling here would mean a migration the first time
# somebody's provider issues a longer key.
_ENCRYPTED = ("sms_api_key_encrypted", "maps_api_key_encrypted", "locationiq_api_key_encrypted")


def upgrade() -> None:
    for column in _ENCRYPTED:
        op.add_column(
            "tenant_settings",
            sa.Column(column, sa.Text(), nullable=False, server_default=""),
        )
    op.add_column(
        "tenant_settings",
        sa.Column("sms_provider", sa.String(20), nullable=False, server_default=""),
    )
    op.add_column(
        "tenant_settings",
        sa.Column(
            "ghanapost_resolver_url",
            sa.String(500),
            nullable=False,
            server_default="",
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant_settings", "ghanapost_resolver_url")
    op.drop_column("tenant_settings", "sms_provider")
    for column in reversed(_ENCRYPTED):
        op.drop_column("tenant_settings", column)
