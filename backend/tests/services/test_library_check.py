import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from finalarr.crypto import SecretBox
from finalarr.db import models as m
from finalarr.db.session import Database
from finalarr.services.library_check import MAX_UNREACHABLE_IN_A_ROW, LibraryChecker, _minutes
from finalarr.sources.sonarr import SonarrResponseError, SonarrUnreachable

from ..fakes import FakeSonarr, make_episodes, make_series

NOW = datetime(2026, 12, 27, 12, tzinfo=UTC)
STRAY = "Slime - S27E01.mkv"


@pytest.fixture
def env(tmp_path):
    db = Database(tmp_path / "f.db")
    db.migrate()
    sonarr = FakeSonarr()
    clock = {"now": NOW}
    sent = []
    checker = LibraryChecker(
        db,
        SecretBox(Fernet.generate_key().decode()),
        on_events=lambda _s, events: sent.extend(json.loads(e.payload_json) for e in events),
        client_factory=lambda _i: sonarr,
        clock=lambda: clock["now"],
        zone=ZoneInfo("Europe/Berlin"),
    )
    with db.session() as s:
        instance = m.SonarrInstance(name="C", url="http://s", api_key_enc="x", webhook_token="t")
        for sid, title in ((1, "Slime"), (2, "Andor"), (3, "Dark")):
            sonarr.add(make_series(sid, title), make_episodes(sid, 1, 2, {1, 2}))
            instance.series.append(m.Series(sonarr_id=sid, title=title))
        s.add(instance)
        s.commit()
    yield db, sonarr, checker, clock, sent
    db.dispose()


def findings(db):
    with db.session() as s:
        return {
            (f.type, f.series.title if f.series else None): (
                json.loads(f.items_json),
                f.ignored_at is not None,
            )
            for f in s.scalars(select(m.LibraryFinding))
        }


def state(db):
    with db.session() as s:
        row = s.scalar(select(m.LibraryCheck))
        return (row.checked, row.failed, row.error)


def next_night(clock):
    clock["now"] += timedelta(days=1)


def ignore_all(db):
    with db.session() as s:
        for row in s.scalars(select(m.LibraryFinding)):
            row.ignored_at = NOW
        s.commit()


def test_first_run_takes_stock_and_later_ones_report(env):
    db, sonarr, checker, clock, sent = env
    sonarr.disk[1] = [STRAY]
    sonarr.unmapped = ["Komi"]
    checker.run()
    assert findings(db) == {
        ("unknown_episode", "Slime"): ([STRAY], False),
        ("unknown_folder", None): (["Komi"], False),
    }
    assert state(db) == (3, 0, None)
    assert sent == []
    next_night(clock)
    sonarr.disk[2] = ["Andor - S09E01.mkv"]
    checker.run()
    assert sent == [{"title": "Andor", "count": 1, "more": 0}]


def test_runs_once_a_night_on_request_and_after_an_interruption(env):
    db, sonarr, checker, clock, _ = env
    runs = lambda: sonarr.calls.count("library_series")  # noqa: E731
    checker.run()
    checker.run()
    assert runs() == 1
    clock["now"] = datetime(2026, 12, 28, 2, 11, tzinfo=UTC)  # 03:11 in Berlin
    checker.run()
    assert runs() == 1
    clock["now"] += timedelta(minutes=2)
    checker.run()
    assert runs() == 2
    for change in ("requested_at", "started_at"):
        clock["now"] += timedelta(minutes=5)
        with db.session() as s:
            setattr(s.scalar(select(m.LibraryCheck)), change, clock["now"])
            s.commit()
        clock["now"] += timedelta(minutes=5)
        checker.run()
        checker.run()
    assert runs() == 4


def test_ignored_stays_ignored_until_something_is_added(env):
    db, sonarr, checker, clock, sent = env
    sonarr.disk[1] = [STRAY, "Slime - S27E02.mkv"]
    checker.run()
    ignore_all(db)
    next_night(clock)
    sonarr.disk[1] = [STRAY]
    checker.run()
    assert findings(db)["unknown_episode", "Slime"][1] is True
    next_night(clock)
    sonarr.disk[1] = [STRAY, "Slime - S27E03.mkv"]
    checker.run()
    assert findings(db)["unknown_episode", "Slime"] == ([STRAY, "Slime - S27E03.mkv"], False)
    assert len(sent) == 1
    next_night(clock)
    sonarr.disk[1] = []
    checker.run()
    assert findings(db) == {}


def test_a_series_that_cannot_be_read_keeps_its_findings(env):
    db, sonarr, checker, clock, _ = env
    sonarr.disk[1] = [STRAY]
    checker.run()
    next_night(clock)
    sonarr.broken[1] = SonarrResponseError("HTTP 500")
    checker.run()
    assert state(db) == (2, 1, None)
    assert ("unknown_episode", "Slime") in findings(db)
    # An unmounted disk: Sonarr tracks files but sees none.
    next_night(clock)
    sonarr.broken.clear()
    sonarr.disk[1] = []
    sonarr.tracked[1] = [("Slime - S01E01.mkv", 1, "24:00")]
    checker.run()
    assert state(db) == (2, 1, None)
    assert ("unknown_episode", "Slime") in findings(db)


def test_unreadable_root_folder_keeps_its_findings(env):
    db, sonarr, checker, clock, _ = env
    sonarr.unmapped = ["Komi"]
    checker.run()
    next_night(clock)
    sonarr.unmapped, sonarr.root_accessible = [], False
    checker.run()
    assert ("unknown_folder", None) in findings(db)
    next_night(clock)
    sonarr.root_accessible = True
    checker.run()
    assert findings(db) == {}


def test_sonarr_going_away_stops_the_run_and_says_so(env):
    db, sonarr, checker, clock, _ = env
    checker.run()
    next_night(clock)
    sonarr.broken = dict.fromkeys((1, 2, 3), SonarrUnreachable("Sonarr cannot be reached"))
    assert len(sonarr.broken) == MAX_UNREACHABLE_IN_A_ROW
    checker.run()
    assert state(db) == (3, 0, "Sonarr cannot be reached")  # counts of the last good run


def test_hints_are_kept_but_not_reported(env):
    db, sonarr, checker, clock, sent = env
    checker.run()
    next_night(clock)
    sonarr.episodes_by_series[3] = make_episodes(3, 1, 2, {1}, **{})
    gap = sonarr.episodes_by_series[3][1].model_copy(update={"monitored": False})
    sonarr.episodes_by_series[3][1] = gap
    checker.run()
    assert findings(db) == {("gap", "Dark"): (["S01E02"], False)}
    assert sent == []


def test_series_unknown_to_finalarr_wait_for_the_next_sync(env):
    db, sonarr, checker, *_ = env
    sonarr.add(make_series(9, "New"))
    sonarr.disk[9] = ["New - S09E01.mkv"]
    checker.run()
    assert findings(db) == {}
    assert state(db) == (3, 0, None)


def test_minutes():
    assert _minutes("24:30") == 24.5
    assert _minutes("1:05:00") == 65
    assert _minutes("") is None
    assert _minutes("soon") is None
