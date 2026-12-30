"""Event type batch_complete: a season delivered as a batch whose count never settled."""

from alembic import op

revision = "0022"
down_revision = "0021"

_OLD = (
    "type IN ('season_announced', 'episodes_available', 'finale_available', "
    "'season_complete', 'part_complete', 'sequel_announced', 'news_mention', "
    "'episode_delayed', 'sonarr_monitored', 'library_findings')"
)
_NEW = _OLD[:-1] + ", 'batch_complete')"


def _event_types(condition: str) -> None:
    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_constraint("ck_events_type", type_="check")
        batch_op.create_check_constraint("ck_events_type", condition)


def upgrade() -> None:
    _event_types(_NEW)


def downgrade() -> None:
    # Foreign keys are off during migrations: remove the deliveries with their events.
    op.execute(
        "DELETE FROM deliveries WHERE event_id IN "
        "(SELECT id FROM events WHERE type = 'batch_complete')"
    )
    op.execute("DELETE FROM events WHERE type = 'batch_complete'")
    _event_types(_OLD)
