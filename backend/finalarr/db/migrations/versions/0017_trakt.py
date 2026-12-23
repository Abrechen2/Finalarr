"""Trakt accounts and cached show watchlists."""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"


def upgrade() -> None:
    with op.batch_alter_table("media_servers") as batch:
        batch.drop_constraint("ck_media_kind", type_="check")
        batch.create_check_constraint("ck_media_kind", "kind IN ('emby','jellyfin','plex','trakt')")
        batch.add_column(
            sa.Column("library_keys_json", sa.Text(), nullable=False, server_default="{}")
        )
        batch.add_column(
            sa.Column("watchlist_json", sa.Text(), nullable=False, server_default="[]")
        )
        batch.add_column(
            sa.Column("allow_follow", sa.Boolean(), nullable=False, server_default=sa.true())
        )


def downgrade() -> None:
    op.execute("DELETE FROM media_servers WHERE kind='trakt'")
    with op.batch_alter_table("media_servers") as batch:
        batch.drop_constraint("ck_media_kind", type_="check")
        batch.create_check_constraint("ck_media_kind", "kind IN ('emby','jellyfin','plex')")
        batch.drop_column("watchlist_json")
        batch.drop_column("library_keys_json")
        batch.drop_column("allow_follow")
