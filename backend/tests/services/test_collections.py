import pytest
import responses
from sqlalchemy import select

from finalarr.db import models as m
from finalarr.services.collections import CollectionWatcher

URL = "http://radarr:7878"


def _movie(i, has_file=True, status="released", collection=(1, "Saga")):
    body = {
        "id": i,
        "title": f"Movie {i}",
        "monitored": True,
        "hasFile": has_file,
        "status": status,
    }
    if collection:
        body["collection"] = {"tmdbId": collection[0], "title": collection[1]}
    return body


@pytest.fixture
def watcher(app):
    db = app.extensions["finalarr.db"]
    box = app.extensions["finalarr.secrets"]
    with db.session() as s:
        s.add(m.RadarrInstance(name="R", url=URL, api_key_enc=box.encrypt("k")))
        s.commit()
    seen = []
    return CollectionWatcher(db, box, on_events=lambda s, events: seen.extend(events)), db, seen


def _sync(watcher, movies):
    with responses.RequestsMock() as rsps:
        rsps.get(f"{URL}/api/v3/movie", json=movies)
        watcher.run()


def test_collection_completes_after_the_baseline(watcher):
    w, db, seen = watcher
    _sync(w, [_movie(1), _movie(2, has_file=False), _movie(3, collection=None)])
    _sync(w, [_movie(1), _movie(2), _movie(3, collection=None)])
    assert not seen
    _sync(w, [_movie(1), _movie(2), _movie(3, collection=None)])
    assert [e.type for e in seen] == ["collection_complete"]
    _sync(w, [_movie(1), _movie(2)])
    assert len(seen) == 1
    with db.session() as s:
        row = s.scalar(select(m.MovieCollection))
        assert (row.title, row.movie_count, row.complete) == ("Saga", 2, True)
        assert s.scalar(select(m.RadarrInstance)).last_error is None


def test_unreachable_radarr_is_recorded_not_raised(watcher):
    w, db, seen = watcher
    with responses.RequestsMock() as rsps:
        rsps.get(f"{URL}/api/v3/movie", status=401)
        w.run()
    with db.session() as s:
        assert "API key" in s.scalar(select(m.RadarrInstance)).last_error
    assert not seen


def test_vanished_collection_is_removed_but_an_empty_answer_is_ignored(watcher):
    w, db, _ = watcher
    _sync(w, [_movie(1), _movie(2)])
    _sync(w, [])
    with db.session() as s:
        assert s.scalar(select(m.MovieCollection)) is not None
    _sync(w, [_movie(5, collection=(9, "Other")), _movie(6, collection=(9, "Other"))])
    with db.session() as s:
        assert [c.tmdb_id for c in s.scalars(select(m.MovieCollection))] == [9]
