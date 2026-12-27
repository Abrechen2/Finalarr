import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import requests
import responses

from finalarr.sources.sonarr import (
    SonarrAuthError,
    SonarrClient,
    SonarrResponseError,
    SonarrUnreachable,
    validate_base_url,
)

FIXTURES = Path(__file__).parents[1] / "fixtures" / "sonarr"
BASE = "http://sonarr.local:8989"


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


@pytest.fixture
def client():
    return SonarrClient(BASE, "secret-key")


@responses.activate
def test_series_list_is_parsed_and_sends_the_key(client):
    responses.get(f"{BASE}/api/v3/series", json=fixture("series.json"))
    series = client.series_list()
    assert responses.calls[0].request.headers["X-Api-Key"] == "secret-key"
    slime = series[0]
    assert (slime.id, slime.tvdb_id, slime.series_type) == (101, 353712, "anime")
    assert slime.poster_url == "https://artworks.thetvdb.com/banners/p.jpg"
    assert [s.season_number for s in slime.seasons] == [0, 3]
    assert series[1].poster_url is None


@responses.activate
def test_episodes_are_parsed_with_optional_fields(client):
    responses.get(f"{BASE}/api/v3/episode", json=fixture("episodes_101.json"))
    episodes = client.episodes(101)
    assert responses.calls[0].request.url.endswith(
        "/api/v3/episode?seriesId=101&includeEpisodeFile=true"
    )
    first, second, finale, ova = episodes
    assert first.air_date_utc == datetime(2024, 4, 5, 15, tzinfo=UTC)
    assert first.absolute_episode_number == 49
    assert second.finale_type is None
    assert finale.finale_type == "season"
    assert ova.air_date_utc is None


@responses.activate
def test_system_status(client):
    responses.get(
        f"{BASE}/api/v3/system/status", json={"appName": "Sonarr", "version": "4.0.15.2941"}
    )
    assert client.system_status().version == "4.0.15.2941"


@responses.activate
@pytest.mark.parametrize("status", [401, 403])
def test_auth_errors(client, status):
    responses.get(f"{BASE}/api/v3/series", status=status)
    with pytest.raises(SonarrAuthError):
        client.series_list()


@responses.activate
def test_server_error_is_a_response_error(client):
    responses.get(f"{BASE}/api/v3/series", status=500, body="boom")
    with pytest.raises(SonarrResponseError, match="500"):
        client.series_list()


@responses.activate
def test_invalid_json_is_a_response_error(client):
    responses.get(f"{BASE}/api/v3/series", body="<html>")
    with pytest.raises(SonarrResponseError):
        client.series_list()


@responses.activate
def test_unexpected_shape_is_a_response_error(client):
    responses.get(f"{BASE}/api/v3/series", json=[{"id": "not-a-number"}])
    with pytest.raises(SonarrResponseError):
        client.series_list()


@responses.activate
def test_redirects_are_not_followed(client):
    responses.get(f"{BASE}/api/v3/series", status=302, headers={"Location": "http://evil/"})
    with pytest.raises(SonarrResponseError, match="redirect"):
        client.series_list()


@responses.activate
@pytest.mark.parametrize("error", [requests.ConnectionError("refused"), requests.Timeout("slow")])
def test_network_problems_are_unreachable(client, error):
    responses.get(f"{BASE}/api/v3/series", body=error)
    with pytest.raises(SonarrUnreachable):
        client.series_list()


def test_api_key_never_appears_in_errors(client):
    with responses.RequestsMock() as mock:
        mock.get(f"{BASE}/api/v3/series", status=500, body="secret-key leaked?")
        with pytest.raises(SonarrResponseError) as info:
            client.series_list()
    assert "secret-key" not in str(info.value)


@pytest.mark.parametrize(
    ("url", "normalised"),
    [
        ("http://sonarr:8989", "http://sonarr:8989"),
        ("https://tv.example.org/sonarr/", "https://tv.example.org/sonarr"),
    ],
)
def test_valid_base_urls(url, normalised):
    assert validate_base_url(url) == normalised


@pytest.mark.parametrize(
    "url", ["ftp://sonarr", "sonarr:8989", "http://", "http://user:pw@host", ""]
)
def test_invalid_base_urls(url):
    with pytest.raises(ValueError):
        validate_base_url(url)


def test_client_rejects_invalid_base_url():
    with pytest.raises(ValueError):
        SonarrClient("file:///etc/passwd", "k")


@responses.activate
def test_single_series(client):
    responses.get(f"{BASE}/api/v3/series/101", json=fixture("series.json")[0])
    assert client.series(101).title.startswith("That Time")


@responses.activate
def test_tags_and_series_tag_ids(client):
    responses.get(
        f"{BASE}/api/v3/tag", json=[{"id": 1, "label": "anime"}, {"id": 2, "label": "kids"}]
    )
    responses.get(f"{BASE}/api/v3/series", json=[{**fixture("series.json")[0], "tags": [1]}])
    assert client.tags() == {1: "anime", 2: "kids"}
    assert client.series_list()[0].tags == (1,)


@responses.activate
def test_monitor_season_changes_only_that_season_and_keeps_every_other_field(client):
    series = {
        "id": 7,
        "title": "Slime",
        "monitored": False,
        "qualityProfileId": 4,
        "seasons": [
            {"seasonNumber": 1, "monitored": False},
            {"seasonNumber": 2, "monitored": False},
        ],
    }
    responses.get(f"{BASE}/api/v3/series/7", json=series)
    responses.put(f"{BASE}/api/v3/series/7", json=series, status=202)
    client.monitor_season(7, 2)
    sent = json.loads(responses.calls[1].request.body)
    assert sent["monitored"] is True and sent["qualityProfileId"] == 4
    assert sent["seasons"] == [
        {"seasonNumber": 1, "monitored": False},
        {"seasonNumber": 2, "monitored": True},
    ]
    assert responses.calls[1].request.headers["X-Api-Key"] == "secret-key"


@responses.activate
def test_search_season_sends_a_season_search_command(client):
    responses.post(f"{BASE}/api/v3/command", json={"id": 1}, status=201)
    client.search_season(7, 2)
    assert json.loads(responses.calls[0].request.body) == {
        "name": "SeasonSearch",
        "seriesId": 7,
        "seasonNumber": 2,
    }


@responses.activate
def test_a_refused_write_is_an_error(client):
    responses.post(f"{BASE}/api/v3/command", status=400)
    with pytest.raises(SonarrResponseError):
        client.search_season(7, 2)


@responses.activate
def test_media_cover_returns_the_image_from_sonarr(client):
    responses.get(
        f"{BASE}/api/v3/mediacover/7/poster-250.jpg",
        body=b"\xff\xd8\xffjpeg",
        content_type="image/jpeg",
    )
    assert client.media_cover(7, "poster-250.jpg") == (b"\xff\xd8\xffjpeg", "image/jpeg")
    assert responses.calls[0].request.headers["X-Api-Key"] == "secret-key"


@responses.activate
def test_media_cover_refuses_what_is_not_an_image(client):
    responses.get(
        f"{BASE}/api/v3/mediacover/7/poster-250.jpg", body="<html>", content_type="text/html"
    )
    with pytest.raises(SonarrResponseError):
        client.media_cover(7, "poster-250.jpg")


@responses.activate
def test_media_cover_accepts_only_raster_images(client):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    responses.get(
        f"{BASE}/api/v3/mediacover/7/poster-250.jpg", body=svg, content_type="image/svg+xml"
    )
    with pytest.raises(SonarrResponseError):
        client.media_cover(7, "poster-250.jpg")


@responses.activate
def test_library_check_reads_paths_files_and_root_folders(client):
    api = f"{BASE}/api/v3"
    series = {"id": 1, "title": "Slime", "path": "/tv/Slime", "alternateTitles": [{"title": "T"}]}
    responses.get(f"{api}/series", json=[series])
    responses.get(f"{api}/filesystem/mediafiles", json=[{"path": "/tv/Slime/a.mkv", "name": "a"}])
    file = {"path": "/tv/Slime/a.mkv", "seasonNumber": 1, "mediaInfo": {"runTime": "24:00"}}
    responses.get(f"{api}/episodefile", json=[file, {"path": "b", "seasonNumber": 1}])
    folder = {"name": "Komi", "path": "/tv/Komi", "relativePath": "Komi"}
    responses.get(
        f"{api}/rootfolder", json=[{"path": "/tv", "accessible": True, "unmappedFolders": [folder]}]
    )
    [slime] = client.library_series()
    assert (slime.path, slime.alternate_titles[0].title) == ("/tv/Slime", "T")
    assert [f.path for f in client.disk_files("/tv/Slime")] == ["/tv/Slime/a.mkv"]
    assert responses.calls[1].request.url.endswith("mediafiles?path=%2Ftv%2FSlime")
    first, second = client.episode_files(1)
    assert (first.media_info.run_time, second.media_info) == ("24:00", None)
    assert client.root_folders()[0].unmapped_folders[0].name == "Komi"


@responses.activate
def test_reading_a_folder_gets_more_time_than_other_requests(client):
    # Sonarr walks the folder on disk for this answer: a cold, large series takes longer than 10 s.
    responses.get(
        f"{BASE}/api/v3/filesystem/mediafiles",
        json=[],
        match=[responses.matchers.request_kwargs_matcher({"timeout": 60})],
    )
    assert client.disk_files("/tv/Slime") == []


@responses.activate
def test_a_folder_that_takes_too_long_names_its_own_limit(client):
    responses.get(f"{BASE}/api/v3/filesystem/mediafiles", body=requests.Timeout())
    with pytest.raises(SonarrUnreachable, match="within 60 s"):
        client.disk_files("/tv/Slime")
