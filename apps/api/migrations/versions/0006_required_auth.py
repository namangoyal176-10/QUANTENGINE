"""Add verification, optional OAuth and personal strategy presets."""

import sqlalchemy as sa
from alembic import op

revision = "0006_required_auth"
down_revision = "0005_live_market"
branch_labels = None
depends_on = None


def account_column(*, primary_key=False):
    return sa.Column(
        "account_id",
        sa.String(32),
        sa.ForeignKey("accounts.id", ondelete="CASCADE"),
        primary_key=primary_key,
        nullable=False,
    )


def upgrade():
    op.create_table(
        "email_verifications",
        account_column(primary_key=True),
        sa.Column("token", sa.String(64), unique=True, nullable=False),
        sa.Column("expires", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "oauth_identities",
        sa.Column("provider", sa.String(12), primary_key=True),
        sa.Column("subject", sa.String(255), primary_key=True),
        account_column(),
    )
    op.create_index("ix_oauth_identities_account_id", "oauth_identities", ["account_id"])
    op.create_table(
        "oauth_attempts",
        sa.Column("state", sa.String(64), primary_key=True),
        sa.Column("provider", sa.String(12), nullable=False),
        sa.Column("verifier", sa.String(64), nullable=False),
        sa.Column("expires", sa.BigInteger(), nullable=False),
    )
    op.create_table(
        "saved_strategies",
        account_column(primary_key=True),
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("created", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("saved_strategies")
    op.drop_table("oauth_attempts")
    op.drop_table("oauth_identities")
    op.drop_table("email_verifications")
