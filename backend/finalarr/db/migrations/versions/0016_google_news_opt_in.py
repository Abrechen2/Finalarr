"""Google News search is off by default from 1.0.1; installations in use keep it on

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-01
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The news box searched Google News for the series title by default. New
    # installations start with it off; one that is already in use (has a Sonarr
    # instance) and never chose keeps what it had.
    op.execute(
        "INSERT INTO settings (key, value_json) "
        "SELECT 'series_news_web', 'true' "
        "WHERE EXISTS (SELECT 1 FROM sonarr_instances) "
        "AND NOT EXISTS (SELECT 1 FROM settings WHERE key = 'series_news_web')"
    )


def downgrade() -> None:
    pass
