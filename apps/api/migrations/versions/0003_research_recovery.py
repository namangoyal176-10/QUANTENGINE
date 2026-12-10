"""Store single-use password resets and historical model evaluations."""

import sqlalchemy as sa
from alembic import op

revision = "0003_research_recovery"
down_revision = "0002_paper_orders"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "password_resets",
        sa.Column("token", sa.String(64), primary_key=True),
        sa.Column("account_id", sa.String(32), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires", sa.BigInteger, nullable=False),
    )
    op.create_index("ix_password_resets_account_id", "password_resets", ["account_id"])
    op.create_table(
        "model_evaluations",
        sa.Column("symbol", sa.String(20), primary_key=True),
        sa.Column("evaluation_id", sa.String(16), primary_key=True),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("result", sa.JSON, nullable=False),
        sa.Column("created", sa.BigInteger, nullable=False),
    )


def downgrade():
    op.drop_table("model_evaluations")
    op.drop_table("password_resets")
