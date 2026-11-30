"""Two requests can both miss the cache and both write the same key (the series page
loads several boxes at once); the second write must not fail."""

import sqlite3
from datetime import timedelta

from sqlalchemy import event

from finalarr.db.session import Database
from finalarr.services.season_sources import JsonCache


def _competing_insert(db: Database, key: str):
    """Right before our INSERT runs, another connection stores the same key."""
    done = []

    def before(conn, cursor, statement, params, context, executemany):
        if not done and statement.lstrip().upper().startswith("INSERT INTO ANILIST_CACHE"):
            done.append(1)
            other = sqlite3.connect(db.path)
            other.execute(
                "INSERT INTO anilist_cache (key, body_json, expires_at)"
                " VALUES (?, '\"theirs\"', '2999-01-01 00:00:00')",
                (key,),
            )
            other.commit()
            other.close()

    event.listen(db.engine, "before_cursor_execute", before)
    return done


def test_a_cache_write_racing_another_one_does_not_fail(tmp_path):
    db = Database(tmp_path / "f.db")
    db.migrate()
    raced = _competing_insert(db, "news:x")
    cache = JsonCache(db)
    assert cache.remember("news:x", timedelta(hours=1), lambda: ["ours"]) == ["ours"]
    assert raced == [1]
    assert cache.get("news:x") == (True, ["ours"])  # the newer value wins
    db.dispose()


def test_the_anilist_media_cache_survives_the_same_race(tmp_path):
    from finalarr.services.anilist_cache import CachedAnilist

    from ..fakes import FakeAnilist

    db = Database(tmp_path / "f.db")
    db.migrate()
    anilist = FakeAnilist()
    media_id = next(iter(anilist.media))
    _competing_insert(db, f"media:{media_id}")
    assert media_id in CachedAnilist(db, anilist).media([media_id])
    db.dispose()
