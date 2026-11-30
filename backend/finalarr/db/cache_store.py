"""Writes to the generic JSON cache table (``anilist_cache``)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from finalarr.db.models import AnilistCache


def store(s: Session, key: str, body_json: str, expires_at: datetime) -> None:
    """Insert or replace one entry in a single statement. Two requests that both missed
    the cache (a series page loads several boxes at once) may write the same key; a
    look-then-insert (``Session.merge``) let the second one fail on the unique key."""
    statement = insert(AnilistCache).values(key=key, body_json=body_json, expires_at=expires_at)
    s.execute(
        statement.on_conflict_do_update(
            index_elements=[AnilistCache.key],
            set_={
                "body_json": statement.excluded.body_json,
                "expires_at": statement.excluded.expires_at,
            },
        )
    )
