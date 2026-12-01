import pytest
from sqlalchemy import select

from finalarr.db import models as m
from finalarr.db.session import Database
from finalarr.services.media_write import write_complete, write_corrections
from finalarr.services.settings_store import save_settings
from finalarr.sources.media import MediaError


class FakeClient:
    def __init__(self, calls, fail=False, lacks=False):
        self.calls, self.fail, self.lacks = calls, fail, lacks

    def set_played(self, user_id, tvdb, marks):
        if self.fail:
            raise MediaError("Emby cannot be reached")
        self.calls.append(("set", user_id, tvdb, marks))
        return [(s, e) for s, e, _ in marks] if self.lacks else []

    def set_played_through(self, user_id, tvdb, position):
        if self.fail:
            raise MediaError("Emby cannot be reached")
        self.calls.append(("through", user_id, tvdb, position))
        return not self.lacks


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "f.db")
    database.migrate()
    with database.session() as s:
        instance = m.SonarrInstance(name="H", url="http://s", api_key_enc="x", webhook_token="t")
        s.add(m.Series(instance=instance, sonarr_id=1, title="Slime", tvdb_id=1007, followed=True))
        emby = m.MediaServer(kind="emby", name="Emby", url="http://e", token_enc="x")
        emby.users = [
            m.MediaUser(remote_id="u1", name="Dennis", selected=True),
            m.MediaUser(remote_id="u2", name="Anna", selected=True),
            m.MediaUser(remote_id="u3", name="Guest", selected=False),
        ]
        plex = m.MediaServer(kind="plex", name="Plex", url="http://p", token_enc="x")
        plex.users = [m.MediaUser(remote_id="p1", name="Kids", selected=True)]
        s.add_all([emby, plex])
        save_settings(s, {"media_write_back": True})
        s.commit()
    yield database
    database.dispose()


def series(s):
    return s.scalar(select(m.Series))


def user(s, name):
    return s.scalar(select(m.MediaUser).where(m.MediaUser.name == name))


def test_corrections_go_to_that_users_server(db):
    calls = []
    with db.session() as s:
        problems = write_corrections(
            s, series(s), user(s, "Dennis").id, [(1, 2)], True, lambda server: FakeClient(calls)
        )
    assert problems == []
    assert calls == [("set", "u1", 1007, [(1, 2, True)])]


def test_watched_it_all_goes_to_every_selected_user_of_writable_servers(db):
    calls = []
    with db.session() as s:
        row = series(s)
        row.watched_through = 100_012
        problems = write_complete(s, row, lambda server: FakeClient(calls))
    assert problems == []
    assert sorted(calls) == [("through", "u1", 1007, 100_012), ("through", "u2", 1007, 100_012)]


def test_nothing_is_written_when_switched_off_or_without_a_tvdb_id(db):
    calls = []
    with db.session() as s:
        save_settings(s, {"media_write_back": False})
        row = series(s)
        row.watched_through = 100_012
        assert write_complete(s, row, lambda server: FakeClient(calls)) == []
        save_settings(s, {"media_write_back": True})
        row.tvdb_id = None
        assert (
            write_corrections(
                s, row, user(s, "Dennis").id, [(1, 1)], True, lambda server: FakeClient(calls)
            )
            == []
        )
        # Taking a correction back (None) never writes.
        row.tvdb_id = 1007
        assert (
            write_corrections(
                s, row, user(s, "Dennis").id, [(1, 1)], None, lambda server: FakeClient(calls)
            )
            == []
        )
    assert calls == []


def test_problems_are_reported_per_server(db):
    with db.session() as s:
        row = series(s)
        row.watched_through = 100_012
        failing = write_complete(s, row, lambda server: FakeClient([], fail=True))
        lacking = write_corrections(
            s, row, user(s, "Dennis").id, [(1, 2)], True, lambda server: FakeClient([], lacks=True)
        )
    assert failing == ["Emby: Emby cannot be reached"]
    assert lacking == ["Emby: S01E02 not in its library"]


def test_taking_back_an_episode_the_server_lacks_is_not_a_problem(db):
    with db.session() as s:
        lacking = write_corrections(
            s,
            series(s),
            user(s, "Dennis").id,
            [(2, 8)],
            False,
            lambda server: FakeClient([], lacks=True),
        )
    assert lacking == []
