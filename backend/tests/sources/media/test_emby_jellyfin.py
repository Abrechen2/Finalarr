from datetime import date

import pytest
import requests
import responses

from finalarr.sources.media import MediaError, client_for
from finalarr.sources.media.emby import EmbyClient, JellyfinClient

URL = "http://emby:8096"


def episode(n, season=1, series="s1", played="2026-11-10T20:15:00.0000000Z"):
    return {
        "Id": f"e{season}{n}",
        "Type": "Episode",
        "SeriesId": series,
        "SeriesName": "Slime",
        "ParentIndexNumber": season,
        "IndexNumber": n,
        "UserData": {"Played": True, "LastPlayedDate": played},
    }


@responses.activate
def test_emby_test_users_and_watched_episodes_with_paging_and_tvdb_ids():
    responses.get(f"{URL}/System/Info", json={"ServerName": "Home Emby", "Version": "4.9.1"})
    responses.get(f"{URL}/Users", json=[{"Id": "u1", "Name": "Erik"}, {"Id": "u2", "Name": "Anna"}])
    page1 = {"Items": [episode(1), episode(2)], "TotalRecordCount": 3}
    page2 = {"Items": [episode(3, played=None)], "TotalRecordCount": 3}
    responses.get(f"{URL}/Users/u1/Items", json=page1)
    responses.get(f"{URL}/Users/u1/Items", json=page2)
    responses.get(
        f"{URL}/Users/u1/Items",
        json={"Items": [{"Id": "s1", "Name": "Slime", "ProviderIds": {"Tvdb": "1007"}}]},
    )
    client = EmbyClient(URL, "key", page_size=2)
    assert client.test() == "Home Emby 4.9.1"
    assert [(u.remote_id, u.name) for u in client.users()] == [("u1", "Erik"), ("u2", "Anna")]
    items = client.watched("u1")
    assert [(i.series_tvdb, i.season, i.episode, i.watched_on) for i in items] == [
        (1007, 1, 1, date(2026, 11, 10)),
        (1007, 1, 2, date(2026, 11, 10)),
        (1007, 1, 3, None),
    ]
    assert items[0].series_title == "Slime"
    first = responses.calls[2].request
    assert first.headers["X-Emby-Token"] == "key"
    assert "IsPlayed=true" in first.url and "IncludeItemTypes=Episode" in first.url
    assert "StartIndex=0" in first.url and "StartIndex=2" in responses.calls[3].request.url
    assert "Ids=s1" in responses.calls[4].request.url


@responses.activate
def test_jellyfin_uses_the_items_route_with_user_id():
    responses.get(f"{URL}/Items", json={"Items": [episode(1, series="s9")], "TotalRecordCount": 1})
    responses.get(f"{URL}/Items", json={"Items": [{"Id": "s9", "ProviderIds": {"tvdb": "55"}}]})
    items = JellyfinClient(URL, "key").watched("u1")
    assert items[0].series_tvdb == 55
    assert "userId=u1" in responses.calls[0].request.url
    # Jellyfin 12 rejects X-Emby-Token and ?api_key; only this header is accepted.
    headers = responses.calls[0].request.headers
    assert headers["Authorization"].startswith('MediaBrowser Client="Finalarr"')
    assert headers["Authorization"].endswith('Token="key"')
    assert "X-Emby-Token" not in headers


@responses.activate
def test_items_without_numbers_or_tvdb_and_specials():
    responses.get(
        f"{URL}/Users/u1/Items",
        json={
            "Items": [
                episode(1, season=0),
                {**episode(2), "IndexNumber": None},
                episode(3, series="s2"),
            ],
            "TotalRecordCount": 3,
        },
    )
    responses.get(
        f"{URL}/Users/u1/Items",
        json={
            "Items": [{"Id": "s1", "ProviderIds": {"Tvdb": "1"}}, {"Id": "s2", "ProviderIds": {}}]
        },
    )
    items = EmbyClient(URL, "key").watched("u1")
    assert [(i.series_tvdb, i.season, i.episode) for i in items] == [(1, 0, 1), (None, 1, 3)]


@responses.activate
@pytest.mark.parametrize(
    "kwargs", [{"status": 401}, {"status": 500}, {"body": "x"}, {"body": requests.Timeout()}]
)
def test_errors_never_leak_the_key(kwargs):
    responses.get(f"{URL}/System/Info", **kwargs)
    with pytest.raises(MediaError) as info:
        EmbyClient(URL, "secret-key").test()
    assert "secret-key" not in str(info.value)


def test_client_for_picks_the_kind():
    assert isinstance(client_for("emby", URL, "k"), EmbyClient)
    assert isinstance(client_for("jellyfin", URL, "k"), JellyfinClient)
    with pytest.raises(ValueError):
        client_for("kodi", URL, "k")


SERIES_PAGE = {
    "Items": [
        {"Id": "s1", "Name": "Slime", "ProviderIds": {"Tvdb": "1007"}},
        {"Id": "s2", "Name": "Other", "ProviderIds": {"Tvdb": "9"}},
    ],
    "TotalRecordCount": 2,
}
EPISODES = {
    "Items": [episode(1), episode(2), episode(1, season=2)],
    "TotalRecordCount": 3,
}


@responses.activate
def test_emby_writes_played_state_back_and_names_what_it_cannot_find():
    responses.get(f"{URL}/Users/u1/Items", json=SERIES_PAGE)
    responses.get(f"{URL}/Users/u1/Items", json=EPISODES)
    responses.post(f"{URL}/Users/u1/PlayedItems/e11", json={})
    responses.delete(f"{URL}/Users/u1/PlayedItems/e12", json={})
    missing = EmbyClient(URL, "key").set_played(
        "u1", 1007, [(1, 1, True), (1, 2, False), (1, 9, True)]
    )
    assert missing == [(1, 9)]
    assert "IncludeItemTypes=Series" in responses.calls[0].request.url
    assert "ParentId=s1" in responses.calls[1].request.url
    assert [(c.request.method, c.request.url.split("?")[0]) for c in responses.calls[2:]] == [
        ("POST", f"{URL}/Users/u1/PlayedItems/e11"),
        ("DELETE", f"{URL}/Users/u1/PlayedItems/e12"),
    ]
    assert responses.calls[2].request.headers["X-Emby-Token"] == "key"


@responses.activate
def test_jellyfin_writes_through_user_played_items():
    responses.get(f"{URL}/Items", json=SERIES_PAGE)
    responses.get(f"{URL}/Items", json=EPISODES)
    responses.post(f"{URL}/UserPlayedItems/e21", json={})
    assert JellyfinClient(URL, "key").set_played("u1", 1007, [(2, 1, True)]) == []
    assert responses.calls[2].request.url == f"{URL}/UserPlayedItems/e21?userId=u1"


@responses.activate
def test_a_series_the_server_does_not_have_writes_nothing():
    responses.get(f"{URL}/Users/u1/Items", json=SERIES_PAGE)
    assert EmbyClient(URL, "key").set_played("u1", 5, [(1, 1, True)]) == [(1, 1)]
    assert len(responses.calls) == 1


@responses.activate
def test_a_refused_write_is_an_error_without_the_token():
    responses.get(f"{URL}/Users/u1/Items", json=SERIES_PAGE)
    responses.get(f"{URL}/Users/u1/Items", json=EPISODES)
    responses.post(f"{URL}/Users/u1/PlayedItems/e11", status=500)
    with pytest.raises(MediaError, match="Emby answered HTTP 500") as error:
        EmbyClient(URL, "key").set_played("u1", 1007, [(1, 1, True)])
    assert "key" not in str(error.value)


def unplayed(n, season=1):
    return {**episode(n, season=season), "UserData": {}}


@responses.activate
def test_mark_everything_up_to_an_episode_as_played():
    responses.get(f"{URL}/Users/u1/Items", json=SERIES_PAGE)
    page = [unplayed(1), unplayed(2), unplayed(3), unplayed(1, season=0)]
    responses.get(f"{URL}/Users/u1/Items", json={"Items": page, "TotalRecordCount": 4})
    responses.post(f"{URL}/Users/u1/PlayedItems/e11", json={})
    responses.post(f"{URL}/Users/u1/PlayedItems/e12", json={})
    assert EmbyClient(URL, "key").set_played_through("u1", 1007, 100_002) is True
    assert [c.request.url.split("/")[-1] for c in responses.calls[2:]] == ["e11", "e12"]


@responses.activate
def test_already_played_episodes_are_not_written_again():
    played = {**episode(1), "UserData": {"Played": True}}
    responses.get(f"{URL}/Users/u1/Items", json=SERIES_PAGE)
    responses.get(
        f"{URL}/Users/u1/Items", json={"Items": [played, unplayed(2)], "TotalRecordCount": 2}
    )
    responses.post(f"{URL}/Users/u1/PlayedItems/e12", json={})
    assert EmbyClient(URL, "key").set_played_through("u1", 1007, 100_002) is True
    assert len(responses.calls) == 3
    responses.reset()
    responses.get(f"{URL}/Users/u1/Items", json=SERIES_PAGE)
    assert EmbyClient(URL, "key").set_played_through("u1", 5, 100_002) is False  # not there


@responses.activate
def test_episode_texts_come_from_the_server_with_its_nfo_data():
    responses.get(f"{URL}/Users/u1/Items", json=SERIES_PAGE)
    rows = {
        "Items": [
            {
                **episode(3),
                "Name": "Folge drei",
                "Overview": "Ein Text aus der NFO.",
                "RunTimeTicks": 14_400_000_000,
            },
            {**episode(1, season=2), "Name": "Two-One"},
        ],
        "TotalRecordCount": 2,
    }
    responses.get(f"{URL}/Users/u1/Items", json=rows)
    texts = EmbyClient(URL, "key").episode_texts("u1", 1007)
    assert "Fields=Overview" in responses.calls[1].request.url
    assert texts == [
        {
            "season": 1,
            "number": 3,
            "title": "Folge drei",
            "overview": "Ein Text aus der NFO.",
            "runtime": 24,
        },
        {"season": 2, "number": 1, "title": "Two-One", "overview": "", "runtime": None},
    ]


@responses.activate
def test_episode_texts_of_a_series_the_server_lacks_are_empty():
    responses.get(f"{URL}/Users/u1/Items", json=SERIES_PAGE)
    assert EmbyClient(URL, "key").episode_texts("u1", 5) == []


@responses.activate
def test_watched_without_total_reads_until_empty_after_full_pages():
    url = f"{URL}/Users/u1/Items"
    for n in (1, 2):
        responses.get(url, json={"Items": [episode(n, series=None)]})
    responses.get(url, json={"Items": []})
    assert [i.episode for i in EmbyClient(URL, "k", page_size=1).watched("u1")] == [1, 2]
    assert "StartIndex=2" in responses.calls[2].request.url


@responses.activate
def test_server_repeating_a_full_page_without_a_total_fails_safely():
    responses.get(f"{URL}/Items", json={"Items": [episode(1, series=None)]})
    with pytest.raises(MediaError, match="incomplete_watch_history"):
        JellyfinClient(URL, "k", page_size=1).watched("u1")


@responses.activate
def test_availability_matches_tvdb_and_ignores_virtual_or_missing_episodes():
    path = f"{URL}/Users/u1/Items"
    responses.get(path, json={"Items": [{"Id": "s1", "ProviderIds": {"Tvdb": "25"}}]})
    responses.get(
        path,
        json={
            "Items": [
                {**episode(1), "LocationType": "Virtual"},
                {**episode(2), "IsMissing": True},
                {**episode(3), "LocationType": "FileSystem", "IndexNumberEnd": 4},
                {**episode(5), "IsPlaceHolder": True},
                {**episode(6), "ParentIndexNumber": None},
            ]
        },
    )
    client = EmbyClient(URL, "key")
    assert client.available_episodes("u1", 25) == {(1, 3), (1, 4)}
    assert "ParentId=s1" in responses.calls[1].request.url
    responses.get(path, json={"Items": [{"Id": "other", "ProviderIds": {"Tvdb": "26"}}]})
    assert client.available_episodes("u1", 25) == set()


@responses.activate
def test_availability_requires_file_evidence_and_respects_the_series():
    url = f"{URL}/Users/u1/Items"
    responses.get(url, json={"Items": [{"Id": "s1", "ProviderIds": {"Tvdb": "25"}}]})
    rows = [
        episode(1),
        {**episode(2), "Path": "/media/episode.mkv"},
        {**episode(3), "LocationType": "FileSystem", "IsMissing": True},
        {**episode(4), "LocationType": "FileSystem", "IsPlaceHolder": True},
        {**episode(5, series="other"), "LocationType": "FileSystem"},
        {**episode(6), "LocationType": "FileSystem", "IndexNumber": None},
        {**episode(7), "LocationType": "Virtual", "Path": "/media/virtual"},
    ]
    responses.get(url, json={"Items": rows})
    assert EmbyClient(URL, "key").available_episodes("u1", 25) == {(1, 2)}
    assert "Fields=Path" in responses.calls[1].request.url


@pytest.mark.parametrize("bad_row", [None, {"ProviderIds": []}, {"ProviderIds": {"Tvdb": "25"}}])
@responses.activate
def test_malformed_emby_series_cannot_confirm_an_import(bad_row):
    responses.get(f"{URL}/Users/u1/Items", json={"Items": [bad_row]})
    with pytest.raises(MediaError):
        EmbyClient(URL, "key").available_episodes("u1", 25)


@responses.activate
def test_availability_in_another_library_with_the_same_tvdb_id():
    url = f"{URL}/Users/u1/Items"
    series = [{"Id": key, "ProviderIds": {"Tvdb": "25"}} for key in ("s1", "s2")]
    responses.get(url, json={"Items": series})
    responses.get(url, json={"Items": []})
    responses.get(url, json={"Items": [{**episode(3, series="s2"), "LocationType": "FileSystem"}]})
    assert EmbyClient(URL, "key").available_episodes("u1", 25) == {(1, 3)}
