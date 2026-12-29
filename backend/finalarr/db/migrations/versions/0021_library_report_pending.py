"""Remember unreported findings without announcing existing inventory."""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"


def upgrade() -> None:
    op.add_column(
        "library_findings",
        sa.Column("report_pending", sa.Boolean, nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("library_findings", "report_pending")
