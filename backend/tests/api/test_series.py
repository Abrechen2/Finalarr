from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from finalarr.db import models as m
from finalarr.services.reconcile_queue import take_all


@pytest.fixture
def library(app, instance):
    """Three series; Slime has a season with episodes."""
    with app.extensions["finalarr.db"].session() as s:
        slime = m.Series(
            instance_id=instance["id"],
            sonarr_id=1,
            title="Slime",
            sort_title="slime",
            title_slug="slime",
            series_type="anime",
            year=2018,
            followed=True,
        )
        season = m.Season(number=3, state="airing", expected_count=4, expected_source="sonarr")
        slime.seasons.append(season)
        for n in range(1, 5):
            season.episodes.append(
                m.Episode(
                    sonarr_episode_id=100 + n,
                    number=n,
                    title=f"E{n}",
                    has_file=n <= 2,
                    air_date_utc=datetime(2026, 1, n * 7, tzinfo=UTC),
                    finale_type="season" if n == 4 else None,
                )
            )
        s.add_all(
            [
                slime,
                m.Series(
                    instance_id=instance["id"],
                    sonarr_id=2,
                    title="Andor",
                    sort_title="andor",
                    monitored=True,
                ),
                m.Series(
                    instance_id=instance["id"],
                    sonarr_id=3,
                    title="Zeta",
                    sort_title="zeta",
                    monitored=False,
                ),
            ]
        )
        s.commit()
        return {"slime": slime.id}


def titles(response):
    return [item["title"] for item in response.get_json()["items"]]


def test_list_sorted_with_season_summaries(api, library):
    body = api.get("/api/v1/series").get_json()
    assert [i["title"] for i in body["items"]] == ["Andor", "Slime", "Zeta"]
    slime = body["items"][1]
    assert slime["seasons"] == [
        {
            "id": slime["seasons"][0]["id"],
            "number": 3,
            "state": "airing",
            "expected": 4,
            "have": 2,
            "missing": 2,
            "disputed": False,
        }
    ]
    assert body["next_cursor"] is None


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("followed=true", ["Slime"]),
        ("followed=false", ["Andor", "Zeta"]),
        ("q=sli", ["Slime"]),
        ("type=anime", ["Slime"]),
        ("type=standard", ["Andor", "Zeta"]),
    ],
)
def test_filters(api, library, query, expected):
    assert titles(api.get(f"/api/v1/series?{query}")) == expected


def test_cursor_pagination(api, library):
    first = api.get("/api/v1/series?limit=2").get_json()
    assert [i["title"] for i in first["items"]] == ["Andor", "Slime"]
    second = api.get(f"/api/v1/series?limit=2&cursor={first['next_cursor']}").get_json()
    assert [i["title"] for i in second["items"]] == ["Zeta"]
    assert second["next_cursor"] is None


def test_bad_query_values_are_400(api, library):
    assert api.get("/api/v1/series?limit=0").status_code == 400
    assert api.get("/api/v1/series?cursor=%%%").status_code == 400
    assert api.get("/api/v1/series?type=movie").status_code == 400


def test_detail_has_episodes_and_sonarr_link(api, library):
    body = api.get(f"/api/v1/series/{library['slime']}").get_json()
    assert body["sonarr_url"] == "http://sonarr:8989/series/slime"
    season = body["seasons"][0]
    assert [e["number"] for e in season["episodes"]] == [1, 2, 3, 4]
    assert season["episodes"][3]["finale_type"] == "season"
    assert season["episodes"][0]["air_date"].startswith("2026-01-07")


def test_detail_404(api):
    assert api.get("/api/v1/series/999").status_code == 404


def test_following_queues_a_reconcile_for_that_series(api, app, library, instance):
    with app.extensions["finalarr.db"].session() as s:
        andor = s.scalar(select(m.Series).where(m.Series.title == "Andor"))
    nudged = []
    app.extensions["finalarr.nudge"] = lambda: nudged.append(1)
    body = api.patch(f"/api/v1/series/{andor.id}", json={"followed": True}).get_json()
    assert body["followed"] is True
    with app.extensions["finalarr.db"].session() as s:
        assert take_all(s) == [(instance["id"], 2)]
    assert nudged == [1]


def test_rule_switches(api, library):
    body = api.patch(
        f"/api/v1/series/{library['slime']}",
        json={"include_specials": True, "respect_monitoring": False},
    ).get_json()
    assert (body["include_specials"], body["respect_monitoring"]) == (True, False)


def test_patch_rejects_unknown_fields(api, library):
    response = api.patch(f"/api/v1/series/{library['slime']}", json={"title": "x"})
    assert response.status_code == 400


def test_follow_all_monitored(api, app, library, instance):
    body = api.post("/api/v1/series/follow-monitored", json={}).get_json()
    assert body == {"followed": 1}
    assert titles(api.get("/api/v1/series?followed=true")) == ["Andor", "Slime"]
    with app.extensions["finalarr.db"].session() as s:
        assert take_all(s) == [(instance["id"], 0)]


def test_follow_all_includes_unmonitored_series_on_request(api, library):
    body = api.post("/api/v1/series/follow-monitored", json={"include_unmonitored": True})
    assert body.get_json()["followed"] >= 2
    assert titles(api.get("/api/v1/series?followed=false")) == []


def test_following_nudges_the_anilist_job(api, app, library):
    nudged = []
    app.extensions["finalarr.nudge_anilist"] = lambda: nudged.append(1)
    with app.extensions["finalarr.db"].session() as s:
        andor = s.scalar(select(m.Series).where(m.Series.title == "Andor"))
    api.patch(f"/api/v1/series/{andor.id}", json={"followed": True})
    api.post("/api/v1/series/follow-monitored", json={})
    assert nudged == [1, 1]


def test_tags_list_and_follow_by_tag(api, app, library):
    with app.extensions["finalarr.db"].session() as s:
        for row in s.scalars(select(m.Series)):
            row.tags_json = '["anime"]' if row.title in ("Zeta", "Slime") else '["kids"]'
        s.scalar(select(m.Series).where(m.Series.title == "Zeta")).monitored = True
        s.commit()
    assert api.get("/api/v1/series/tags").get_json() == ["anime", "kids"]
    assert api.post("/api/v1/series/follow-monitored", json={"tag": "anime"}).get_json() == {
        "followed": 1
    }
    assert titles(api.get("/api/v1/series?followed=true")) == ["Slime", "Zeta"]
    assert api.get("/api/v1/series").get_json()["items"][0]["tags"] == ["kids"]


def test_series_news_endpoint(api, app, library):
    from finalarr.sources.feeds import FeedItem

    seen = []

    def fake_fetch(url):
        seen.append(url)
        return [
            FeedItem(
                "Slime season 4 part 3 dated",
                "https://news.example/1",
                datetime.now(UTC),
                "Example",
            )
        ]

    app.extensions["finalarr.news_fetch"] = fake_fetch
    off = api.get(f"/api/v1/series/{library['slime']}/news?lang=en").get_json()
    assert (off["web_enabled"], seen) == (False, [])  # opt-in: nothing sent to Google
    api.patch("/api/v1/settings", json={"series_news_web": True})
    body = api.get(f"/api/v1/series/{library['slime']}/news?lang=en").get_json()
    assert body["web_enabled"] is True
    assert body["items"][0]["title"] == "Slime season 4 part 3 dated"
    assert "hl=en-US" in seen[0]
    api.patch("/api/v1/settings", json={"series_news_web": False})
    assert api.get(f"/api/v1/series/{library['slime']}/news").get_json() == {
        "items": [],
        "web_enabled": False,
        "web_error": False,
    }
    assert api.get("/api/v1/series/999/news").status_code == 404
    assert api.get(f"/api/v1/series/{library['slime']}/news?lang=xx").status_code == 400


def test_detail_carries_sonarr_details_and_delays(api, app, library):
    with app.extensions["finalarr.db"].session() as s:
        slime = s.get(m.Series, library["slime"])
        slime.overview, slime.network, slime.runtime = "Slime story", "Tokyo MX", 24
        slime.genres_json, slime.fanart_url = '["Anime"]', "https://img/fanart.jpg"
        slime.seasons[0].episodes[2].delayed_from = datetime(2026, 1, 14, tzinfo=UTC)
        s.commit()
    body = api.get(f"/api/v1/series/{library['slime']}").get_json()
    assert body["details"] == {
        "overview": "Slime story",
        "network": "Tokyo MX",
        "runtime": 24,
        "genres": ["Anime"],
        # Served by Finalarr from Sonarr, not loaded from TVDB by the browser.
        "fanart_url": f"/api/v1/series/{library['slime']}/fanart",
    }
    assert body["waiting"]["key"]
    episodes = body["seasons"][0]["episodes"]
    assert episodes[2]["delayed_from"].startswith("2026-01-14")
    assert episodes[0]["delayed_from"] is None


def test_series_extras_endpoint(api, app, library):
    from finalarr.services.season_sources import JsonCache
    from finalarr.services.series_extras import ExtrasSources

    app.extensions["finalarr.extras"] = ExtrasSources(
        cache=JsonCache(app.extensions["finalarr.db"]), tvmaze=None
    )
    body = api.get(f"/api/v1/series/{library['slime']}/extras").get_json()
    assert set(body) >= {"next_episode", "trailer", "watch", "channel", "dub", "errors"}
    assert api.get("/api/v1/series/999/extras").status_code == 404


def follow_mode(app, title):
    with app.extensions["finalarr.db"].session() as s:
        row = s.scalar(select(m.Series).where(m.Series.title == title))
        return row.followed, row.follow_mode


def test_manual_follow_is_always_unfollow_is_never_and_auto_can_come_back(api, app, library):
    andor = api.get("/api/v1/series?q=Andor").get_json()["items"][0]
    assert andor["follow_mode"] == "auto"
    api.patch(f"/api/v1/series/{andor['id']}", json={"followed": True})
    assert follow_mode(app, "Andor") == (True, "always")
    api.patch(f"/api/v1/series/{andor['id']}", json={"followed": False})
    assert follow_mode(app, "Andor") == (False, "never")
    body = api.patch(f"/api/v1/series/{andor['id']}", json={"follow_mode": "auto"}).get_json()
    assert (body["followed"], body["follow_mode"]) == (False, "auto")
    assert api.patch(f"/api/v1/series/{andor['id']}", json={"follow_mode": "x"}).status_code == 400


def test_follow_all_respects_never_and_marks_always(api, app, library):
    with app.extensions["finalarr.db"].session() as s:
        s.scalar(select(m.Series).where(m.Series.title == "Andor")).follow_mode = "never"
        s.commit()
    assert api.post("/api/v1/series/follow-monitored", json={}).get_json() == {"followed": 0}
    assert follow_mode(app, "Andor") == (False, "never")


def _watch(app, title, episodes):
    with app.extensions["finalarr.db"].session() as s:
        series = s.scalar(select(m.Series).where(m.Series.title == title))
        server = m.MediaServer(kind="emby", name="Emby", url="http://e", token_enc="x")
        user = m.MediaUser(remote_id="u1", name="Dennis", selected=True)
        server.users = [user]
        s.add(server)
        s.flush()
        s.add_all(
            m.WatchedEpisode(
                user_id=user.id, series_id=series.id, season_number=1, episode_number=n
            )
            for n in episodes
        )
        s.commit()


def test_detail_and_list_carry_watched_state_and_filters(api, app, library):
    _watch(app, "Slime", [1, 2])
    detail = api.get(f"/api/v1/series/{library['slime']}").get_json()
    assert detail["watch"]["users"][0]["watched"] == 2
    viewer = detail["watch"]["viewers"][0]
    assert viewer["name"] == "Dennis"
    assert detail["watch"]["episodes"]["1x1"] == [viewer["id"]]
    listed = {i["title"]: i for i in api.get("/api/v1/series").get_json()["items"]}
    assert listed["Slime"]["watched"] == 2 and listed["Andor"]["watched"] == 0
    assert titles(api.get("/api/v1/series?watch=started")) == ["Slime"]
    assert titles(api.get("/api/v1/series?follow=auto")) == titles(api.get("/api/v1/series"))
    assert api.get("/api/v1/series?watch=nope").status_code == 400
    assert api.get("/api/v1/series?follow=nope").status_code == 400


def test_watched_corrections_endpoint(api, app, library):
    _watch(app, "Slime", [1])
    viewer = api.get(f"/api/v1/series/{library['slime']}").get_json()["watch"]["viewers"][0]
    url = f"/api/v1/series/{library['slime']}/watched"
    body = api.post(
        url, json={"user_id": viewer["id"], "episodes": [[1, 2], [1, 3]], "watched": True}
    )
    assert body.status_code == 200
    watch = body.get_json()
    assert sorted(watch["episodes"]) == ["1x1", "1x2", "1x3"]
    assert watch["corrected"] == ["1x2", "1x3"]
    undo = api.post(url, json={"user_id": viewer["id"], "episodes": [[1, 2]], "watched": None})
    assert undo.get_json()["corrected"] == ["1x3"]
    assert (
        api.post(url, json={"user_id": 999, "episodes": [[1, 1]], "watched": True}).status_code
        == 404
    )
    assert (
        api.post(url, json={"user_id": viewer["id"], "episodes": [], "watched": True}).status_code
        == 400
    )
    assert (
        api.post(
            "/api/v1/series/999/watched", json={"user_id": 1, "episodes": [[1, 1]], "watched": True}
        ).status_code
        == 404
    )


def test_mark_a_series_as_watched_in_full(api, library):
    sid = library["slime"]
    body = api.patch(f"/api/v1/series/{sid}", json={"watched_complete": True}).get_json()
    assert body["watch"]["complete"] is True
    body = api.patch(f"/api/v1/series/{sid}", json={"watched_complete": False}).get_json()
    assert body["watch"]["complete"] is False


def test_watched_marks_are_written_back_when_switched_on(api, app, library):
    calls = []

    class Client:
        def set_played(self, user_id, tvdb, marks):
            calls.append(("set", user_id, tvdb, marks))
            return []

        def set_played_through(self, user_id, tvdb, position):
            calls.append(("through", user_id, tvdb, position))
            return True

    app.extensions["finalarr.media_client"] = lambda kind, url, token: Client()
    with app.extensions["finalarr.db"].session() as s:
        slime = s.get(m.Series, library["slime"])
        slime.tvdb_id = 1007
        server = m.MediaServer(
            kind="jellyfin",
            name="JF",
            url="http://j",
            token_enc=app.extensions["finalarr.secrets"].encrypt("t"),
        )
        server.users = [m.MediaUser(remote_id="u1", name="Dennis", selected=True)]
        s.add(server)
        s.commit()
        user_id = server.users[0].id
    sid = library["slime"]
    body = api.post(
        f"/api/v1/series/{sid}/watched",
        json={"user_id": user_id, "episodes": [[1, 1]], "watched": True},
    )
    assert body.get_json()["write_back"] == [] and calls == []  # off by default
    api.patch("/api/v1/settings", json={"media_write_back": True})
    body = api.post(
        f"/api/v1/series/{sid}/watched",
        json={"user_id": user_id, "episodes": [[1, 1]], "watched": True},
    )
    assert body.status_code == 200
    assert calls == [("set", "u1", 1007, [(1, 1, True)])]
    detail = api.patch(f"/api/v1/series/{sid}", json={"watched_complete": True}).get_json()
    assert detail["write_back"] == []
    assert calls[-1][:3] == ("through", "u1", 1007)


def test_list_items_say_what_comes_next_and_how_far_it_was_watched(api, app, library):
    items = {i["title"]: i for i in api.get("/api/v1/series").get_json()["items"]}
    assert items["Slime"]["waiting"]["key"]  # followed: a waiting state
    assert items["Andor"]["waiting"] == {"key": "not_followed"}
    assert items["Slime"]["watch_state"] is None  # no media server, nothing watched
    api.patch(f"/api/v1/series/{library['slime']}", json={"watched_complete": True})
    items = {i["title"]: i for i in api.get("/api/v1/series").get_json()["items"]}
    assert items["Slime"]["watch_state"] == "finished"


def test_specials_disappear_everywhere_when_switched_off(api, app, library):
    sid = library["slime"]
    with app.extensions["finalarr.db"].session() as s:
        slime = s.get(m.Series, sid)
        specials = m.Season(number=0)
        specials.episodes.append(m.Episode(sonarr_episode_id=900, number=1, has_file=True))
        slime.seasons.append(specials)
        s.commit()

    def numbers():
        detail = api.get(f"/api/v1/series/{sid}").get_json()
        listed = next(i for i in api.get("/api/v1/series").get_json()["items"] if i["id"] == sid)
        return [x["number"] for x in detail["seasons"]], [x["number"] for x in listed["seasons"]]

    assert 0 in numbers()[0] and 0 in numbers()[1]  # on by default
    api.patch("/api/v1/settings", json={"specials_enabled": False})
    assert 0 not in numbers()[0] and 0 not in numbers()[1]
    api.patch("/api/v1/settings", json={"specials_enabled": True})
    assert 0 in numbers()[0]


def test_media_links_only_for_selected_known_libraries(api, app, library):
    import json

    from sqlalchemy import select

    from finalarr.db import models as m

    with app.extensions["finalarr.db"].session() as s:
        series = s.scalar(select(m.Series).limit(1))
        series.tvdb_id = 123
        sid = series.id
        for kind in ("emby", "plex", "jellyfin"):
            server = m.MediaServer(
                kind=kind,
                name=kind,
                url="https://library.test",
                token_enc="never-in-url",
                library_keys_json=json.dumps({"123": "item/1", "machine": "plexid"}),
            )
            server.users.append(m.MediaUser(remote_id="abc", name="A", selected=kind != "emby"))
            s.add(server)
        s.commit()
    links = api.get(f"/api/v1/series/{sid}").get_json()["library_links"]
    assert {row["name"] for row in links} == {"plex", "jellyfin"}
    assert all("item%2F1" in row["url"] and "never-in-url" not in row["url"] for row in links)


def test_series_insights_keep_import_and_detection_distinct(api, app, library):
    with app.extensions["finalarr.db"].session() as s:
        series = s.scalar(select(m.Series).where(m.Series.title == "Slime"))
        sid = series.id
        series.genres_json = '["Adventure","Fantasy"]'
        other = s.scalar(select(m.Series).where(m.Series.id != sid))
        other.genres_json = '["Adventure"]'
        episodes = series.seasons[0].episodes
        episodes[0].imported_at = datetime(2026, 1, 2, tzinfo=UTC)
        s.add(
            m.Event(
                series_id=sid,
                type="episodes_available",
                fingerprint="demo-insights",
                payload_json='{"season":3,"episodes":[1,2]}',
            )
        )
        s.commit()
    data = api.get(f"/api/v1/series/{sid}").get_json()
    assert data["similar"][0]["genres"] == ["Adventure"]
    timeline = data["timeline"]
    assert [row["episode"] for row in timeline if row["kind"] == "reported"] == [2]
    assert [row["at"] for row in timeline if row["kind"] == "import"] == [
        "2026-01-02T00:00:00+00:00"
    ]
