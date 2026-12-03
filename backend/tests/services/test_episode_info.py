from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from finalarr.db import models as m
from finalarr.db.session import Database
from finalarr.services.episode_info import EpisodeSources, episode_info
from finalarr.services.season_sources import JsonCache
from finalarr.sources.media import MediaError
from finalarr.sources.tmdb import TmdbError


class FakeTmdb:
    def __init__(self, rows=None, fail=False):
        self.rows, self.fail, self.calls = rows or [], fail, []

    def tv_id_for_tvdb(self, tvdb_id):
        self.calls.append(("find", tvdb_id))
        return 95396

    def season_episodes(self, tv_id, season, language):
        self.calls.append(("season", tv_id, season, language))
        if self.fail:
            raise TmdbError("TMDB cannot be reached")
        return self.rows


class FakeSonarr:
    def episodes(self, series_id):
        from finalarr.sources.sonarr import SonarrEpisode

        def episode(n, title, overview):
            return SonarrEpisode.model_validate(
                {
                    "id": n,
                    "seriesId": series_id,
                    "seasonNumber": 1,
                    "episodeNumber": n,
                    "title": title,
                    "overview": overview,
                    "runtime": 24,
                }
            )

        return [episode(1, "One", "English one."), episode(2, "Two", "English two.")]


class FakeMedia:
    def __init__(self, fail=False):
        self.fail = fail

    def episode_texts(self, user_id, tvdb):
        if self.fail:
            raise MediaError("Emby cannot be reached")
        return [
            {
                "season": 1,
                "number": 2,
                "title": "Zwei",
                "overview": "Text aus der NFO.",
                "runtime": 25,
            }
        ]


@pytest.fixture
def env(tmp_path):
    db = Database(tmp_path / "f.db")
    db.migrate()
    with db.session() as s:
        instance = m.SonarrInstance(name="H", url="http://s", api_key_enc="x", webhook_token="t")
        series = m.Series(instance=instance, sonarr_id=7, tvdb_id=371980, title="Severance")
        season = m.Season(number=1)
        season.episodes += [
            m.Episode(
                sonarr_episode_id=71,
                number=1,
                title="db one",
                has_file=True,
                air_date_utc=datetime(2026, 10, 7, 12, 30, tzinfo=UTC),
            ),
            m.Episode(sonarr_episode_id=72, number=2, title="db two", finale_type="season"),
            m.Episode(sonarr_episode_id=73, number=3, title="db three"),
        ]
        series.seasons.append(season)
        server = m.MediaServer(kind="emby", name="Emby", url="http://e", token_enc="x")
        server.users = [m.MediaUser(remote_id="u1", name="Dennis", selected=True)]
        s.add_all([series, server])
        s.commit()
    yield db
    db.dispose()


def sources(db, tmdb=None, media=None, sonarr=None):
    return EpisodeSources(
        JsonCache(db),
        tmdb,
        lambda instance: sonarr or FakeSonarr(),
        lambda server: media or FakeMedia(),
    )


def season(s):
    return s.scalar(select(m.Season))


DE_ROWS = [
    {
        "number": 1,
        "title": "Eins",
        "overview": "Deutscher Text.",
        "runtime": 24,
        "air_date": "2026-10-07",
    },
    {"number": 2, "title": "", "overview": "", "runtime": None, "air_date": None},
]


def test_german_prefers_tmdb_then_the_media_server_then_sonarr(env):
    tmdb = FakeTmdb(DE_ROWS)
    with env.session() as s:
        info = episode_info(s, season(s), "de", sources(env, tmdb))
    one, two, three = info["episodes"]
    assert (one["title"], one["overview"], one["source"], one["fallback"]) == (
        "Eins",
        "Deutscher Text.",
        "tmdb",
        False,
    )
    # Not translated on TMDB: the server's NFO text, then Sonarr's title; marked as a fallback.
    assert (two["title"], two["overview"], two["source"], two["fallback"]) == (
        "Zwei",
        "Text aus der NFO.",
        "media",
        True,
    )
    # Nobody knows episode 3: the title Finalarr stored, no text.
    assert (three["title"], three["overview"], three["source"]) == ("db three", "", None)
    assert (one["has_file"], two["finale"], one["air_date"]) == (
        True,
        True,
        "2026-10-07T12:30:00+00:00",
    )
    assert info["language"] == "de" and info["errors"] == []
    assert info["links"]["tmdb"] == "https://www.themoviedb.org/tv/95396/season/1"
    assert ("season", 95396, 1, "de") in tmdb.calls


def test_english_uses_sonarr_first(env):
    with env.session() as s:
        info = episode_info(s, season(s), "en", sources(env, FakeTmdb(DE_ROWS)))
    one = info["episodes"][0]
    assert (one["title"], one["overview"], one["source"], one["fallback"]) == (
        "One",
        "English one.",
        "sonarr",
        False,
    )


def test_a_failing_source_is_named_and_the_others_still_answer(env):
    with env.session() as s:
        info = episode_info(
            s, season(s), "de", sources(env, FakeTmdb(fail=True), media=FakeMedia(fail=True))
        )
    assert info["errors"] == ["tmdb", "media"]
    assert [e["overview"] for e in info["episodes"]] == ["English one.", "English two.", ""]
    assert all(e["fallback"] for e in info["episodes"][:2])


def test_remote_answers_are_cached(env):
    tmdb = FakeTmdb(DE_ROWS)
    with env.session() as s:
        episode_info(s, season(s), "de", sources(env, tmdb))
        episode_info(s, season(s), "de", sources(env, tmdb))
    assert len([c for c in tmdb.calls if c[0] == "season"]) == 1


def test_without_tmdb_or_media_server_sonarr_answers(env):
    with env.session() as s:
        s.query(m.MediaServer).delete()
        s.commit()
        info = episode_info(s, season(s), "de", sources(env, None))
    assert info["episodes"][0]["source"] == "sonarr"
    assert "tmdb" not in info["links"]


def test_placeholder_titles_are_not_titles(env):
    with env.session() as s:
        for episode in season(s).episodes:
            episode.title = "TBA"
        s.commit()
        info = episode_info(s, season(s), "de", sources(env, FakeTmdb([])))
    assert info["episodes"][2]["title"] == ""  # nobody knows, and "TBA" is not a title
