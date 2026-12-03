from finalarr.db import models as m
from finalarr.sources.sonarr import SonarrEpisode


class FakeSonarr:
    def episodes(self, series_id):
        return [
            SonarrEpisode.model_validate(
                {
                    "id": 1,
                    "seriesId": series_id,
                    "seasonNumber": 1,
                    "episodeNumber": 1,
                    "title": "One",
                    "overview": "English one.",
                    "runtime": 24,
                }
            )
        ]


def _season(app):
    with app.extensions["finalarr.db"].session() as s:
        instance = m.SonarrInstance(name="H", url="http://s", api_key_enc="x", webhook_token="t")
        series = m.Series(instance=instance, sonarr_id=7, tvdb_id=5, title="Slime", followed=True)
        season = m.Season(number=1)
        season.episodes.append(m.Episode(sonarr_episode_id=71, number=1, title="db"))
        series.seasons.append(season)
        s.add(series)
        s.commit()
        return season.id


def test_season_episodes_in_the_asked_language(api, app):
    app.extensions["finalarr.sonarr_client"] = lambda instance: FakeSonarr()
    sid = _season(app)
    body = api.get(f"/api/v1/seasons/{sid}/episodes?lang=en").get_json()
    assert body["language"] == "en"
    assert [(e["number"], e["title"], e["overview"], e["source"]) for e in body["episodes"]] == [
        (1, "One", "English one.", "sonarr")
    ]


def test_bad_language_and_unknown_season(api, app):
    sid = _season(app)
    assert api.get(f"/api/v1/seasons/{sid}/episodes?lang=fr").status_code == 400
    assert api.get("/api/v1/seasons/999/episodes").status_code == 404


def test_episode_info_needs_the_login(client, app):
    sid = _season(app)
    assert client.get(f"/api/v1/seasons/{sid}/episodes").status_code == 401
