from datetime import UTC, date, datetime

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from finalarr.crypto import SecretBox
from finalarr.db import models as m
from finalarr.db.session import Database
from finalarr.services.reconcile_queue import take_all
from finalarr.services.settings_store import save_settings
from finalarr.services.watch_sync import WatchSync
from finalarr.sources.media import MediaError, MediaUserInfo, WatchedItem, client_for

NOW = datetime(2026, 11, 14, 12, tzinfo=UTC)
RECENT = date(2026, 11, 10)
OLD = date(2026, 8, 1)


class FakeClient:
    def __init__(self, users, watched, fail=False):
        self._users, self._watched, self.fail, self.asked = users, watched, fail, []

    def test(self):
        return "Fake 1.0"

    def users(self):
        if self.fail:
            raise MediaError("Emby cannot be reached")
        return self._users

    def watched(self, user_id):
        self.asked.append(user_id)
        return self._watched.get(user_id, [])


def w(tvdb, season, episode, on=RECENT, title="Show"):
    return WatchedItem(tvdb, title, season, episode, on)


@pytest.fixture
def env(tmp_path):
    db = Database(tmp_path / "f.db")
    db.migrate()
    box = SecretBox(Fernet.generate_key().decode())
    with db.session() as s:
        instance = m.SonarrInstance(
            name="Home", url="http://s:1", api_key_enc="x", webhook_token="t"
        )
        s.add_all(
            [
                m.Series(instance=instance, sonarr_id=1, tvdb_id=100, title="Slime"),
                m.Series(instance=instance, sonarr_id=2, tvdb_id=200, title="Andor"),
                m.Series(
                    instance=instance, sonarr_id=3, tvdb_id=300, title="Old", follow_mode="never"
                ),
                m.Series(
                    instance=instance,
                    sonarr_id=4,
                    tvdb_id=400,
                    title="Kept",
                    followed=True,
                    follow_mode="always",
                ),
            ]
        )
        server = m.MediaServer(
            kind="emby", name="Emby", url="http://emby", token_enc=box.encrypt("k")
        )
        server.users = [
            m.MediaUser(remote_id="u1", name="Erik", selected=True),
            m.MediaUser(remote_id="u2", name="Anna", selected=False),
        ]
        s.add(server)
        s.commit()
    yield db, box
    db.dispose()


def run(env, client):
    db, box = env
    newly = []
    WatchSync(
        db,
        box,
        client_factory=lambda server: client,
        clock=lambda: NOW,
        on_follow=lambda s, series: newly.extend(x.title for x in series),
    ).run()
    return newly


def series(db, title):
    with db.session() as s:
        return s.scalar(select(m.Series).where(m.Series.title == title))


USERS = [MediaUserInfo("u1", "Erik"), MediaUserInfo("u2", "Anna"), MediaUserInfo("u3", "Guest")]


def test_watched_series_are_followed_automatically(env):
    client = FakeClient(
        USERS,
        {
            "u1": [
                w(100, 1, 1),
                w(100, 1, 2),  # Slime: 2 recent → follow
                w(200, 1, 1),
                w(200, 0, 1),  # Andor: 1 regular + a special → no
                w(300, 1, 1),
                w(300, 1, 2),  # Old: never → stays unfollowed
                w(999, 1, 1, title="Not in Sonarr"),
                w(None, 1, 1, title="No TVDB"),
            ],
            "u2": [w(200, 1, 2), w(200, 1, 3)],  # Anna is not selected
        },
    )
    assert run(env, client) == ["Slime"]
    db, _ = env
    assert client.asked == ["u1"]
    assert series(db, "Slime").followed and series(db, "Slime").follow_mode == "auto"
    assert not series(db, "Andor").followed
    assert not series(db, "Old").followed
    with db.session() as s:
        assert take_all(s) == [(1, 1)]
        server = s.scalar(select(m.MediaServer))
        assert server.last_error is None and server.last_sync_at is not None
        assert server.unmatched_json == '["No TVDB", "Not in Sonarr"]'
        assert [u.name for u in server.users] == ["Erik", "Anna", "Guest"]
        assert s.query(m.WatchedEpisode).count() == 6  # only Erik, matched series only


def test_old_views_do_not_count_and_thresholds_are_settings(env):
    db, _ = env
    old = FakeClient(USERS, {"u1": [w(100, 1, 1, OLD), w(100, 1, 2, OLD)]})
    assert run(env, old) == []
    with db.session() as s:
        save_settings(s, {"auto_follow_days": 120, "auto_follow_min_episodes": 2})
        s.commit()
    assert run(env, old) == ["Slime"]


def test_auto_follow_can_be_switched_off(env):
    db, _ = env
    with db.session() as s:
        save_settings(s, {"auto_follow": False})
        s.commit()
    assert run(env, FakeClient(USERS, {"u1": [w(100, 1, 1), w(100, 1, 2)]})) == []
    with db.session() as s:
        assert s.query(m.WatchedEpisode).count() == 2  # watched state is still shown


def test_a_rescan_replaces_the_users_state_and_drops_unselected_users(env):
    db, _ = env
    run(env, FakeClient(USERS, {"u1": [w(100, 1, 1), w(100, 1, 2)]}))
    with db.session() as s:
        s.add(m.WatchedEpisode(user_id=2, series_id=2, season_number=1, episode_number=1))
        s.commit()
    run(env, FakeClient(USERS, {"u1": [w(100, 1, 3)]}))
    with db.session() as s:
        rows = s.execute(select(m.WatchedEpisode.user_id, m.WatchedEpisode.episode_number)).all()
    assert rows == [(1, 3)]


def test_a_failing_server_keeps_its_data_and_records_the_error(env):
    db, _ = env
    run(env, FakeClient(USERS, {"u1": [w(100, 1, 1)]}))
    run(env, FakeClient(USERS, {}, fail=True))
    with db.session() as s:
        assert s.scalar(select(m.MediaServer)).last_error == "Emby cannot be reached"
        assert s.query(m.WatchedEpisode).count() == 1


def test_users_gone_from_the_server_are_removed(env):
    db, _ = env
    run(env, FakeClient([MediaUserInfo("u1", "Erik")], {"u1": []}))
    with db.session() as s:
        assert [u.remote_id for u in s.scalars(select(m.MediaUser))] == ["u1"]


def test_servers_without_play_dates_use_the_day_finalarr_first_sees_an_episode(env):
    # Emby often reports Played without LastPlayedDate (e.g. marked as watched by a sync
    # tool). The first sync is the baseline: nothing in it counts as recent.
    db, _ = env
    old = [w(100, 1, n, on=None) for n in range(1, 6)]
    assert run(env, FakeClient(USERS, {"u1": old})) == []
    with db.session() as s:
        assert s.scalar(select(m.MediaUser).where(m.MediaUser.remote_id == "u1")).baseline_at
    newer = [*old, w(200, 1, 1, on=None), w(200, 1, 2, on=None)]
    assert run(env, FakeClient(USERS, {"u1": newer})) == ["Andor"]
    with db.session() as s:
        dates = dict(
            s.execute(
                select(m.WatchedEpisode.series_id, m.WatchedEpisode.watched_on).where(
                    m.WatchedEpisode.episode_number == 1
                )
            ).all()
        )
    assert dates == {1: None, 2: NOW.date()}
    # the date sticks on later syncs
    run(env, FakeClient(USERS, {"u1": newer}))
    with db.session() as s:
        assert (
            s.scalar(
                select(m.WatchedEpisode.watched_on).where(
                    m.WatchedEpisode.series_id == 2, m.WatchedEpisode.episode_number == 2
                )
            )
            == NOW.date()
        )


def test_a_token_that_cannot_be_decrypted_is_an_error_not_a_crash(env):
    db, _ = env
    other_key = SecretBox(Fernet.generate_key().decode())
    with db.session() as s:
        s.scalar(select(m.MediaServer)).token_enc = other_key.encrypt("t")
        s.commit()
    WatchSync(db, env[1], clock=lambda: NOW).run()
    with db.session() as s:
        assert "FINALARR_SECRET_KEY" in s.scalar(select(m.MediaServer)).last_error


@pytest.mark.parametrize("kind", ["plex", "emby", "jellyfin"])
@pytest.mark.parametrize("last_total", [3, None, 0])
def test_truncated_history_keeps_last_sync_until_confirmed_empty(env, kind, last_total):
    db, box = env
    run(env, FakeClient(USERS, {"u1": [w(100, 1, 7)]}))
    with db.session() as s:
        server = s.get_one(m.MediaServer, 1)
        server.kind = kind
        s.commit()

    client = client_for(kind, "http://media.test", "test")
    client.users = lambda: USERS
    if kind == "plex":
        pages = [
            {"Metadata": [{"type": "movie"}], "size": 1, "totalSize": 3},
            {"size": 0, "totalSize": last_total},
            {"size": 0, "totalSize": 0},
        ]
    else:
        pages = [
            {"Items": [{"ParentIndexNumber": 1, "IndexNumber": 8}], "TotalRecordCount": 3},
            {"Items": [], "TotalRecordCount": last_total},
            {"Items": [], "TotalRecordCount": 0},
        ]
    client._get = lambda *args, **kwargs: pages.pop(0)
    sync = WatchSync(db, box, client_factory=lambda _: client)
    sync.sync_server(1)
    with db.session() as s:
        assert s.scalars(select(m.WatchedEpisode.episode_number)).all() == [7]
        server = s.get_one(m.MediaServer, 1)
        assert server.last_sync_at == NOW
        assert server.last_error == "incomplete_watch_history"
    sync.sync_server(1)
    with db.session() as s:
        assert s.scalar(select(m.WatchedEpisode)) is None
        assert s.get_one(m.MediaServer, 1).last_error is None
