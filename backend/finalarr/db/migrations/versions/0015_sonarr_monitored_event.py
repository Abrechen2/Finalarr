"""event when Finalarr monitored a new season in Sonarr

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-29
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

_OLD = (
    "type IN ('season_announced', 'episodes_available', 'finale_available', "
    "'season_complete', 'part_complete', 'sequel_announced', 'news_mention', "
    "'episode_delayed')"
)
_NEW = _OLD[:-1] + ", 'sonarr_monitored')"


def upgrade() -> None:
    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_constraint("ck_events_type", type_="check")
        batch_op.create_check_constraint("ck_events_type", _NEW)


def downgrade() -> None:
    # Foreign keys are off during migrations: remove the deliveries with their events.
    op.execute(
        "DELETE FROM deliveries WHERE event_id IN "
        "(SELECT id FROM events WHERE type = 'sonarr_monitored')"
    )
    op.execute("DELETE FROM events WHERE type = 'sonarr_monitored'")
    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_constraint("ck_events_type", type_="check")
        batch_op.create_check_constraint("ck_events_type", _OLD)
