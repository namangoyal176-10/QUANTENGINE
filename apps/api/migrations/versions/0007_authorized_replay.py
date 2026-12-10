"""Freeze authorized candle windows for private virtual replay."""

import sqlalchemy as sa
from alembic import op

revision = "0007_authorized_replay"
down_revision = "0006_required_auth"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("replays", sa.Column("authorized_observations", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("replays") as batch:
        batch.drop_column("authorized_observations")
