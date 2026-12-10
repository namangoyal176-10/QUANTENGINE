"""Persist conditional orders and the paper simulation clock."""

import sqlalchemy as sa
from alembic import op

revision = "0002_paper_orders"
down_revision = "0001_workspace"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "paper_cursors",
        sa.Column("account_id", sa.String(32), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("index", sa.Integer, nullable=False),
    )
    op.create_table(
        "paper_intents",
        sa.Column("account_id", sa.String(32), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("key", sa.String(36), primary_key=True),
        sa.Column("created", sa.BigInteger, nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("order", sa.JSON, nullable=False),
        sa.Column("reservation", sa.BigInteger, nullable=False),
    )


def downgrade():
    op.drop_table("paper_intents")
    op.drop_table("paper_cursors")
