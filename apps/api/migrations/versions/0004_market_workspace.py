"""Add the market catalogue and private market data workspace."""

import sqlalchemy as sa
from alembic import op

revision = "0004_market_workspace"
down_revision = "0003_research_recovery"
branch_labels = None
depends_on = None


def _owner():
    return sa.Column(
        "account_id", sa.String(32), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )


def upgrade():
    op.create_table(
        "market_instruments",
        sa.Column("symbol", sa.String(20), primary_key=True),
        sa.Column("name", sa.String(220), nullable=False),
        sa.Column("sector", sa.String(50), nullable=False),
        sa.Column("instrument_key", sa.String(120), nullable=False, unique=True),
        sa.Column("exchange", sa.String(10), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("synced_at", sa.BigInteger, nullable=False),
    )
    op.create_index("ix_market_instruments_sector", "market_instruments", ["sector"])
    op.create_table(
        "historical_imports",
        _owner(),
        sa.Column("symbol", sa.String(20), primary_key=True),
        sa.Column("source", sa.String(160), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("rows", sa.JSON, nullable=False),
        sa.Column("quality", sa.JSON, nullable=False),
        sa.Column("synced_at", sa.BigInteger, nullable=False),
    )
    op.create_table(
        "provider_checks",
        _owner(),
        sa.Column("provider", sa.String(20), primary_key=True),
        sa.Column("checked_at", sa.BigInteger, nullable=False),
        sa.Column("success_at", sa.BigInteger),
        sa.Column("detail", sa.String(250)),
    )
    op.create_table(
        "workspace_evaluations",
        _owner(),
        sa.Column("symbol", sa.String(20), primary_key=True),
        sa.Column("evaluation_id", sa.String(16), primary_key=True),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("result", sa.JSON, nullable=False),
        sa.Column("created", sa.BigInteger, nullable=False),
    )

    op.create_table(
        "shadow_forecasts",
        _owner(),
        sa.Column("forecast_id", sa.String(24), primary_key=True),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("outcome", sa.JSON),
        sa.Column("created", sa.BigInteger, nullable=False),
    )
    op.create_index("ix_shadow_forecasts_symbol", "shadow_forecasts", ["symbol"])


def downgrade():
    for table in (
        "shadow_forecasts",
        "workspace_evaluations",
        "provider_checks",
        "historical_imports",
        "market_instruments",
    ):
        op.drop_table(table)
