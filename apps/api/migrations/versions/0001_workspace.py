"""Initial account, session, paper and replay schema."""

from alembic import op
from sqlalchemy import JSON, BigInteger, Boolean, Column, ForeignKey, Integer, String

revision = "0001_workspace"
down_revision = None
branch_labels = None
depends_on = None


def owner(*, primary_key=True):
    return Column(
        "account_id",
        String(32),
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=primary_key,
    )


def upgrade():
    op.create_table(
        "accounts",
        Column("id", String(32), primary_key=True),
        Column("email", String(320), unique=True),
        Column("password", String(255)),
        Column("demo", Boolean, nullable=False),
        Column("admin", Boolean, nullable=False),
        Column("profile", JSON, nullable=False),
        Column("progress", JSON, nullable=False),
        Column("watchlist", JSON, nullable=False),
        Column("starting_cash", BigInteger, nullable=False),
        Column("cash", BigInteger, nullable=False),
    )
    op.create_table(
        "sessions",
        Column("token", String(64), primary_key=True),
        owner(primary_key=False),
        Column("expires", BigInteger, nullable=False),
    )
    op.create_index("ix_sessions_account_id", "sessions", ["account_id"])
    op.create_index("ix_sessions_expires", "sessions", ["expires"])
    op.create_table(
        "positions",
        owner(),
        Column("symbol", String(20), primary_key=True),
        Column("shares", Integer, nullable=False),
        Column("basis", BigInteger, nullable=False),
    )
    op.create_table(
        "paper_fills",
        owner(),
        Column("key", String(36), primary_key=True),
        Column("created", BigInteger, nullable=False),
        Column("order", JSON, nullable=False),
        Column("result", JSON, nullable=False),
        Column("cash_delta", BigInteger, nullable=False),
        Column("realized", BigInteger, nullable=False),
    )
    op.create_index("ix_paper_fills_created", "paper_fills", ["created"])
    op.create_table(
        "replays",
        owner(),
        Column("id", String(32), primary_key=True),
        Column("symbol", String(20), nullable=False),
        Column("seed", String(32), nullable=False),
        Column("cursor", Integer, nullable=False),
        Column("first", Integer, nullable=False),
        Column("stop", Integer, nullable=False),
        Column("cash", BigInteger, nullable=False),
        Column("shares", Integer, nullable=False),
        Column("events", JSON, nullable=False),
        Column("pending", JSON),
    )


def downgrade():
    for table in ("replays", "paper_fills", "positions", "sessions", "accounts"):
        op.drop_table(table)
