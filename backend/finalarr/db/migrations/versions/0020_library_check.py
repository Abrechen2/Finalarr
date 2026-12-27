"""Library check: findings, state per Sonarr instance and the event about new findings."""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"

_OLD = (
    "type IN ('season_announced', 'episodes_available', 'finale_available', "
    "'season_complete', 'part_complete', 'sequel_announced', 'news_mention', "
    "'episode_delayed', 'sonarr_monitored')"
)
_NEW = _OLD[:-1] + ", 'library_findings')"


def _event_types(condition: str) -> None:
    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_constraint("ck_events_type", type_="check")
        batch_op.create_check_constraint("ck_events_type", condition)


def upgrade() -> None:
    op.create_table(
        "library_checks",
        sa.Column(
            "instance_id",
            sa.Integer,
            sa.ForeignKey("sonarr_instances.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("requested_at", sa.DateTime(timezone=True)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("error", sa.Text),
        sa.Column("checked", sa.Integer),
        sa.Column("failed", sa.Integer, nullable=False, server_default="0"),
    )
    op.create_table(
        "library_findings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "instance_id",
            sa.Integer,
            sa.ForeignKey("sonarr_instances.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("series_id", sa.Integer, sa.ForeignKey("series.id", ondelete="CASCADE")),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("key", sa.String(1000), nullable=False),
        sa.Column("season", sa.Integer),
        sa.Column("items_json", sa.Text, nullable=False),
        sa.Column("details_json", sa.Text, nullable=False),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ignored_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("instance_id", "type", "key"),
    )
    op.create_index("ix_library_findings_series_id", "library_findings", ["series_id"])
    _event_types(_NEW)


def downgrade() -> None:
    # Foreign keys are off during migrations: remove the deliveries with their events.
    op.execute(
        "DELETE FROM deliveries WHERE event_id IN "
        "(SELECT id FROM events WHERE type = 'library_findings')"
    )
    op.execute("DELETE FROM events WHERE type = 'library_findings'")
    _event_types(_OLD)
    op.drop_table("library_findings")
    op.drop_table("library_checks")
