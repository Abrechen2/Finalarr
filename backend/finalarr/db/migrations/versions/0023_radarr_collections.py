"""Radarr instances, movie collections and the collection_complete event."""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"

_OLD = (
    "type IN ('season_announced', 'episodes_available', 'finale_available', "
    "'season_complete', 'part_complete', 'sequel_announced', 'news_mention', "
    "'episode_delayed', 'sonarr_monitored', 'library_findings', 'batch_complete')"
)
_NEW = _OLD[:-1] + ", 'collection_complete')"


def _event_types(condition: str) -> None:
    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_constraint("ck_events_type", type_="check")
        batch_op.create_check_constraint("ck_events_type", condition)


def upgrade() -> None:
    op.create_table(
        "radarr_instances",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("api_key_enc", sa.Text, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default="1"),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "movie_collections",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "instance_id",
            sa.Integer,
            sa.ForeignKey("radarr_instances.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tmdb_id", sa.Integer, nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("movie_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("have_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("complete", sa.Boolean, nullable=False, server_default="0"),
        sa.Column("memory_json", sa.Text),
        sa.UniqueConstraint("instance_id", "tmdb_id"),
    )
    _event_types(_NEW)


def downgrade() -> None:
    # Foreign keys are off during migrations: remove the deliveries with their events.
    op.execute(
        "DELETE FROM deliveries WHERE event_id IN "
        "(SELECT id FROM events WHERE type = 'collection_complete')"
    )
    op.execute("DELETE FROM events WHERE type = 'collection_complete'")
    _event_types(_OLD)
    op.drop_table("movie_collections")
    op.drop_table("radarr_instances")
