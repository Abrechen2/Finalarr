from datetime import UTC, datetime

import pytest
import responses
from sqlalchemy import select

from finalarr.db import models as m
from finalarr.services.reconciler import Reconciler

from ..fakes import FakeSonarr, make_episodes, make_series

ITEMS = "http://emby:8096/Users/viewer/Items"
GATE = {"require_emby_availability": True}


@pytest.fixture
def library(app, instance):
    db = app.extensions["finalarr.db"]
    box = app.extensions["finalarr.secrets"]
    with db.session() as s:
        server = m.MediaServer(
            name="Home", kind="emby", url="http://emby:8096", token_enc=box.encrypt("test")
        )
        server.users = [
            m.MediaUser(remote_id="ignored", name="A"),
            m.MediaUser(remote_id="viewer", name="B", selected=True),
        ]
        s.add(server)
        s.commit()
    sonarr = FakeSonarr()
    reconciler = Reconciler(
        db, box, client_factory=lambda _: sonarr, clock=lambda: datetime(2026, 5, 1, tzinfo=UTC)
    )

    def sync(*files):
        sonarr.add(make_series(1, "The Station"), make_episodes(1, 1, 3, set(files)))
        reconciler.reconcile(instance["id"], 1)

    return db, sync


def test_gate_is_strict_and_off_by_default(api):
    assert api.get("/api/v1/settings").json["require_emby_availability"] is False
    assert (
        api.patch("/api/v1/settings", json={"require_emby_availability": "yes"}).status_code == 400
    )
    assert api.patch("/api/v1/settings", json=GATE).json["require_emby_availability"] is True


@responses.activate
def test_pending_import_survives_outage_and_partial_indexing(api, library):
    db, sync = library
    api.patch("/api/v1/settings", json=GATE)
    sync(1)  # silent baseline
    assert not responses.calls
    responses.get(ITEMS, status=503)
    sync(1, 2, 3)
    with db.session() as s:
        season = s.scalar(select(m.Season))
        assert all(e.has_file for e in season.episodes)
        assert season.state == "aired"
        assert not s.scalar(select(m.Event))
        preview = f"/api/v1/seasons/{season.id}/evaluate?dry_run=true"
    assert api.post(preview).json["events"] == []
    assert len(responses.calls) == 1

    def indexed(*numbers):
        responses.get(ITEMS, json={"Items": [{"Id": "show", "ProviderIds": {"Tvdb": "1001"}}]})
        rows = [
            {"ParentIndexNumber": 1, "IndexNumber": n, "LocationType": "FileSystem"}
            for n in numbers
        ]
        responses.get(ITEMS, json={"Items": rows})

    indexed(2)
    sync(1, 2, 3)
    indexed(2, 3)
    sync(1, 2, 3)
    sync(1, 2, 3)
    assert len(responses.calls) == 5
    events = api.get("/api/v1/events").json["items"]
    assert [(e["type"], e["payload"]["episodes"]) for e in events] == [
        ("season_complete", [3]),
        ("episodes_available", [2]),
    ]


@responses.activate
def test_missing_selected_user_holds_files_until_gate_disabled(api, library):
    db, sync = library
    with db.session() as s:
        s.scalar(select(m.MediaServer)).enabled = False
        s.commit()
    api.patch("/api/v1/settings", json=GATE)
    sync()
    sync(1)
    assert api.get("/api/v1/events").json["items"] == []
    api.patch("/api/v1/settings", json={"require_emby_availability": False})
    sync(1)
    assert api.get("/api/v1/events").json["items"][0]["payload"]["episodes"] == [1]
    assert not responses.calls
