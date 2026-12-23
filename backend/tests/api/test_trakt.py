import json
from datetime import UTC, datetime

import pytest
import requests
from sqlalchemy import select

from finalarr.db import models as m
from finalarr.services.watch_sync import WatchSync
from finalarr.sources.media import MediaError
from finalarr.sources.media.trakt import API, AUTH, TraktAccount

ROOT = "/api/v1/media-servers/trakt/"
SHOW = {"title": "Slime", "ids": {"tvdb": 12, "trakt": 1}}


@pytest.fixture
def responses(monkeypatch):
    docs = {
        AUTH + "device/code": {
            "device_code": "private-code",
            "verification_url": "https://auth.trakt.tv/activate",
            "user_code": "ABC",
            "interval": 5,
            "expires_in": 600,
        },
        AUTH + "device/token": {
            "access_token": "access",
            "refresh_token": "refresh",
            "expires_in": 86400,
        },
        API + "users/me": {"username": "Alex", "ids": {"slug": "alex"}},
        API + "sync/watchlist/shows": [{"show": SHOW}],
        API + "sync/watched/shows": [
            {
                "show": SHOW,
                "seasons": [
                    {
                        "number": 1,
                        "episodes": [
                            {"number": n, "last_watched_at": datetime.now(UTC).isoformat()}
                            for n in (1, 2)
                        ],
                    }
                ],
            }
        ],
    }

    def request(method, url, **kwargs):
        response = requests.Response()
        if url.startswith(API):
            assert kwargs["headers"]["Authorization"] == "Bearer access"
        body = docs[url]
        response.status_code = body if isinstance(body, int) else 200
        response._content = json.dumps(body).encode()
        return response

    monkeypatch.setattr(requests, "request", request)
    return docs


def test_preview_confirm_sync_reconnect_and_failure(api, app, instance, responses):
    db = app.extensions["finalarr.db"]
    box = app.extensions["finalarr.secrets"]
    with db.session() as s:
        series = m.Series(
            instance_id=instance["id"],
            sonarr_id=1,
            tvdb_id=12,
            title="Slime",
            followed=False,
            follow_mode="auto",
        )
        s.add(series)
        s.commit()
        sid = series.id
    device = api.post(
        ROOT + "device", json={"client_id": "test", "client_secret": "private-secret"}
    ).get_json()
    assert device["user_code"] == "ABC"
    assert "private" not in str(device)
    assert api.post(ROOT + "confirm", json={"ticket": device["ticket"]}).status_code == 400
    preview = api.post(ROOT + "preview", json={"ticket": device["ticket"]}).get_json()
    assert preview["matched"] == ["Slime"]
    assert preview["episodes"] == 2
    assert preview["listed"] == 1
    assert api.get("/api/v1/media-servers").get_json() == []
    result = api.post(ROOT + "confirm", json={"ticket": preview["ticket"]}).get_json()
    assert not result["allow_follow"]
    assert result["token"] == "***"
    sync = WatchSync(db, box)
    sync.run()
    sync.run()
    assert api.get(ROOT + "watchlist").get_json()["shows"][0]["ids"] == [sid]
    with db.session() as s:
        assert s.query(m.WatchedEpisode).count() == 2
        assert not s.get_one(m.Series, sid).followed
        server = s.get_one(m.MediaServer, result["id"])
        creds = json.loads(box.decrypt(server.token_enc))
        creds["expires"] = 0
        server.token_enc = box.encrypt(json.dumps(creds))
        s.commit()
    responses[AUTH + "token"] = {
        "access_token": "access",
        "refresh_token": "rotated",
        "expires_in": 86400,
    }
    responses[API + "sync/watched/shows"] = 429
    sync.run()
    with db.session() as s:
        server = s.get_one(m.MediaServer, result["id"])
        assert "429" in server.last_error
        assert json.loads(box.decrypt(server.token_enc))["refresh"] == "rotated"
        assert len(list(s.scalars(select(m.WatchedEpisode)))) == 2


def test_bad_history_never_becomes_empty(responses):
    responses[API + "sync/watched/shows"] = [{"show": SHOW}]
    with pytest.raises(MediaError):
        TraktAccount({"client_id": "test", "access": "access"}).watched("alex")


def test_watchlist_follows_pages_and_rejects_truncation(monkeypatch):
    def page(method, url, **kwargs):
        n = kwargs["params"]["page"]
        response = requests.Response()
        response.status_code = 200
        response.headers.update(
            {
                "X-Pagination-Page-Count": "2",
                "X-Pagination-Item-Count": str(total),
                "X-Pagination-Page": str(n),
            }
        )
        response._content = json.dumps([{"show": {**SHOW, "title": str(n)}}]).encode()
        return response

    monkeypatch.setattr(requests, "request", page)
    client = TraktAccount({"client_id": "test", "access": "access"})
    total = 2
    assert [s["title"] for s in client.watchlist()] == ["1", "2"]
    total = 3
    with pytest.raises(MediaError):
        client.watchlist()


def test_pending_device_and_backoff(api, responses):
    device = api.post(
        ROOT + "device", json={"client_id": "test", "client_secret": "example"}
    ).get_json()
    for code in (400, 429):
        responses[AUTH + "device/token"] = code
        data = api.post(ROOT + "preview", json={"ticket": device["ticket"]}).get_json()
        assert data["pending"]
        assert bool(data.get("slow")) == (code == 429)


def test_explicit_follow_permission_can_be_changed(api, app, instance, responses):
    db = app.extensions["finalarr.db"]
    with db.session() as s:
        series = m.Series(
            instance_id=instance["id"],
            sonarr_id=1,
            tvdb_id=12,
            title="Slime",
            followed=False,
            follow_mode="auto",
        )
        s.add(series)
        s.commit()
        sid = series.id
    device = api.post(
        ROOT + "device", json={"client_id": "test", "client_secret": "example"}
    ).get_json()
    preview = api.post(ROOT + "preview", json={"ticket": device["ticket"]}).get_json()
    account = api.post(ROOT + "confirm", json={"ticket": preview["ticket"]}).get_json()
    url = f"/api/v1/media-servers/{account['id']}"
    assert api.patch(url, json={"allow_follow": True}).get_json()["allow_follow"]
    WatchSync(db, app.extensions["finalarr.secrets"]).run()
    with db.session() as s:
        assert s.get_one(m.Series, sid).followed
    assert api.patch(url, json={"allow_follow": False}).get_json()["allow_follow"] is False
