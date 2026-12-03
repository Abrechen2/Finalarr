"""Titles, texts and dates for the episodes of one season.

Sonarr's own texts are English (TheTVDB), so for a German interface the order is TMDB
(asked in the app's language), then the media server (its NFO files and metadata), then
Sonarr. Each field takes the first source that has it; an episode whose text did not come
from the first choice is marked ``fallback`` so the UI can say it is not in the app's
language. Remote answers are cached; a failing source is named in ``errors``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from finalarr.crypto import SecretDecryptError
from finalarr.db import models as m
from finalarr.services.season_sources import ID_TTL, MISSING_ID_TTL, JsonCache
from finalarr.sources.media import MediaError
from finalarr.sources.sonarr import SonarrError
from finalarr.sources.tmdb import TmdbClient, TmdbError

Row = dict[str, Any]
TMDB_TTL = timedelta(hours=24)
LOCAL_TTL = timedelta(hours=6)
MEDIA_KINDS = ("emby", "jellyfin")
FINALES = ("season", "series")
# Which source answers first, by interface language.
ORDER = {"de": ("tmdb", "media", "sonarr"), "en": ("sonarr", "media", "tmdb")}


@dataclass(frozen=True)
class EpisodeSources:
    cache: JsonCache
    tmdb: TmdbClient | None
    sonarr: Callable[[m.SonarrInstance], Any]
    media: Callable[[m.MediaServer], Any]


def _tmdb(
    client: TmdbClient, cache: JsonCache, tvdb: int, season: int, language: str
) -> tuple[int, dict[int, Row]]:
    show = cache.remember(
        f"tmdb:show:{tvdb}", ID_TTL, lambda: client.tv_id_for_tvdb(tvdb), MISSING_ID_TTL
    )
    if show is None:
        return 0, {}
    rows = cache.remember(
        f"epinfo:tmdb:{show}:{season}:{language}",
        TMDB_TTL,
        lambda: client.season_episodes(show, season, language),
    )
    return int(show), {r["number"]: r for r in rows}


def _sonarr(sources: EpisodeSources, series: m.Series, season: int) -> dict[int, Row]:
    def fetch() -> list[dict[str, Any]]:
        client = sources.sonarr(series.instance)
        return [
            {
                "season": e.season_number,
                "number": e.episode_number,
                "title": e.title,
                "overview": e.overview,
                "runtime": e.runtime,
            }
            for e in client.episodes(series.sonarr_id)
        ]

    rows = sources.cache.remember(f"epinfo:sonarr:{series.id}", LOCAL_TTL, fetch)
    return {r["number"]: r for r in rows if r["season"] == season}


def _media(sources: EpisodeSources, s: Session, series: m.Series, season: int) -> dict[int, Row]:
    user = s.scalar(
        select(m.MediaUser)
        .join(m.MediaServer)
        .where(
            m.MediaUser.selected.is_(True),
            m.MediaServer.enabled.is_(True),
            m.MediaServer.kind.in_(MEDIA_KINDS),
        )
        .order_by(m.MediaUser.id)
    )
    if user is None or series.tvdb_id is None:
        return {}
    tvdb = series.tvdb_id
    rows = sources.cache.remember(
        f"epinfo:media:{series.id}:{user.server_id}",
        LOCAL_TTL,
        lambda: sources.media(user.server).episode_texts(user.remote_id, tvdb),
    )
    return {r["number"]: r for r in rows if r["season"] == season}


# What TheTVDB writes for a title nobody has announced yet.
PLACEHOLDERS = frozenset({"tba", "tbd", "n/a"})


def _first(candidates: list[tuple[str, Row]], field: str) -> tuple[str, str] | None:
    for name, row in candidates:
        value = str(row.get(field) or "").strip()
        if value and not (field == "title" and value.lower() in PLACEHOLDERS):
            return name, value
    return None


def _real_title(title: str) -> str:
    return "" if title.strip().lower() in PLACEHOLDERS else title


def episode_info(
    s: Session, season: m.Season, language: str, sources: EpisodeSources
) -> dict[str, Any]:
    series = season.series
    order = ORDER.get(language, ORDER["en"])
    errors: list[str] = []
    links: dict[str, str] = {}
    found: dict[str, dict[int, Row]] = {}
    for name in order:
        try:
            if name == "tmdb" and sources.tmdb is not None and series.tvdb_id is not None:
                show, found["tmdb"] = _tmdb(
                    sources.tmdb, sources.cache, series.tvdb_id, season.number, language
                )
                if show:
                    links["tmdb"] = f"https://www.themoviedb.org/tv/{show}/season/{season.number}"
            elif name == "media":
                found["media"] = _media(sources, s, series, season.number)
            elif name == "sonarr":
                found["sonarr"] = _sonarr(sources, series, season.number)
        except (TmdbError, MediaError, SonarrError, SecretDecryptError):
            errors.append(name)
    episodes = []
    for episode in sorted(season.episodes, key=lambda e: e.number):
        candidates = [
            (n, found[n][episode.number]) for n in order if episode.number in found.get(n, {})
        ]
        title = _first(candidates, "title")
        text = _first(candidates, "overview")
        chosen = text or title
        source = chosen[0] if chosen else None
        runtime = next((row["runtime"] for _, row in candidates if row.get("runtime")), None)
        aired = episode.air_date_utc
        episodes.append(
            {
                "number": episode.number,
                "title": title[1] if title else _real_title(episode.title),
                "overview": text[1] if text else "",
                "air_date": (aired if aired.tzinfo else aired.replace(tzinfo=UTC)).isoformat()
                if aired
                else None,
                "runtime": runtime,
                "has_file": episode.has_file,
                "monitored": episode.monitored,
                "finale": episode.finale_type in FINALES,
                "source": source,
                # Not in the interface language: the first choice had nothing for it.
                "fallback": language == "de" and source is not None and source != order[0],
            }
        )
    return {"language": language, "episodes": episodes, "errors": errors, "links": links}
