"""Persist private worker state and public index membership metadata."""

import sqlalchemy as sa
from alembic import op

revision = "0005_live_market"
down_revision = "0004_market_workspace"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("market_instruments", sa.Column("index_memberships", sa.JSON(), nullable=True))
    op.create_table(
        "live_market_state",
        sa.Column("account_id", sa.String(32), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("channel", sa.String(20), primary_key=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("updated", sa.BigInteger(), nullable=False),
    )


def downgrade():
    op.drop_table("live_market_state")
    with op.batch_alter_table("market_instruments") as batch:
        batch.drop_column("index_memberships")
