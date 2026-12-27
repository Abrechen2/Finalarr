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
        body = docs[url]
        if url.startswith(API):
            assert kwargs["headers"]["Authorization"] == "Bearer access"
        else:
            docs["sent"].append((url.removeprefix(AUTH), kwargs["json"]))
        if isinstance(body, list):
            body = _page(body, kwargs["params"], response)
        response.status_code = body if isinstance(body, int) else 200
        response._content = json.dumps(body).encode()
        return response

    docs["sent"] = []
    monkeypatch.setattr(requests, "request", request)
    return docs


def _page(rows, params, response):
    """Trakt since 2026-07-03: at most 100 rows a page, the last page repeats when
    asked for more, and seasons only with ``extended=progress``."""
    size = min(int(params.get("limit", 100)), 100)
    pages = max(1, -(-len(rows) // size))
    page = min(int(params.get("page", 1)), pages)
    response.headers.update(
        {
            "X-Pagination-Page": str(page),
            "X-Pagination-Limit": str(size),
            "X-Pagination-Page-Count": str(pages),
            "X-Pagination-Item-Count": str(len(rows)),
        }
    )
    rows = rows[(page - 1) * size : page * size]
    if params.get("extended") != "progress":
        rows = [{k: v for k, v in row.items() if k != "seasons"} for row in rows]
    return rows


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


def test_new_apps_connect_without_a_client_secret(api, app, responses):
    device = api.post(ROOT + "device", json={"client_id": "test", "client_secret": ""}).get_json()
    preview = api.post(ROOT + "preview", json={"ticket": device["ticket"]}).get_json()
    account = api.post(ROOT + "confirm", json={"ticket": preview["ticket"]}).get_json()
    db, box = app.extensions["finalarr.db"], app.extensions["finalarr.secrets"]
    with db.session() as s:
        server = s.get_one(m.MediaServer, account["id"])
        creds = json.loads(box.decrypt(server.token_enc))
        server.token_enc = box.encrypt(json.dumps({**creds, "expires": 0}))
        s.commit()
    responses[AUTH + "token"] = {
        "access_token": "access",
        "refresh_token": "rotated",
        "expires_in": 604800,
    }
    WatchSync(db, box).run()
    assert [route for route, _ in responses["sent"]] == ["device/code", "device/token", "token"]
    assert not any("client_secret" in body for _, body in responses["sent"])
    with db.session() as s:
        assert s.get_one(m.MediaServer, account["id"]).last_error is None


def test_a_client_secret_from_an_older_app_is_still_sent(api, responses):
    device = api.post(ROOT + "device", json={"client_id": "test", "client_secret": "old"})
    api.post(ROOT + "preview", json={"ticket": device.get_json()["ticket"]})
    assert responses["sent"][-1][1]["client_secret"] == "old"


def test_history_reads_every_page(responses):
    row = responses[API + "sync/watched/shows"][0]
    responses[API + "sync/watched/shows"] = [
        {**row, "show": {"title": str(n), "ids": {"tvdb": n, "trakt": n}}} for n in range(250)
    ]
    items = TraktAccount({"client_id": "test", "access": "access"}).watched("alex")
    assert len(items) == 500
    assert {i.series_tvdb for i in items} == set(range(250))


def test_a_full_page_without_a_page_count_is_not_the_whole_history(monkeypatch):
    def request(method, url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps([{"show": SHOW, "seasons": []}] * 100).encode()
        return response

    monkeypatch.setattr(requests, "request", request)
    with pytest.raises(MediaError):
        TraktAccount({"client_id": "test", "access": "access"}).watched("alex")


@pytest.mark.parametrize(
    ("status", "message"), [(410, "code expired"), (418, "declined"), (404, "HTTP 404")]
)
def test_a_code_that_cannot_succeed_says_why(api, responses, status, message):
    device = api.post(ROOT + "device", json={"client_id": "test"}).get_json()
    responses[AUTH + "device/token"] = status
    answer = api.post(ROOT + "preview", json={"ticket": device["ticket"]})
    assert answer.status_code == 502
    assert message in answer.get_json()["error"]["message"]


def test_unknown_client_id_and_expired_login_say_what_to_do(api, responses):
    responses[AUTH + "device/code"] = 401
    answer = api.post(ROOT + "device", json={"client_id": "typo"})
    assert "client ID" in answer.get_json()["error"]["message"]
    responses[AUTH + "token"] = 400
    with pytest.raises(MediaError, match="connect the account again"):
        TraktAccount({"client_id": "test", "refresh": "old", "expires": 0}, lambda _: None)
