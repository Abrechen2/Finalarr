"""Collect a channel's reports into an hourly or daily message."""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"


def upgrade() -> None:
    op.add_column("channels", sa.Column("digest", sa.String(6)))


def downgrade() -> None:
    op.drop_column("channels", "digest")
