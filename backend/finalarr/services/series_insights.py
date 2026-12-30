"""Local recommendations and source-labelled episode dates."""

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from finalarr.db import models as m


def _utc(value: datetime) -> str:
    return (value if value.tzinfo else value.replace(tzinfo=UTC)).astimezone(UTC).isoformat()


def similar(s: Session, series: m.Series) -> list[dict[str, Any]]:
    genres = set(json.loads(series.genres_json or "[]"))
    if not genres:
        return []
    matches = []
    query = (
        select(
            m.Series.id,
            m.Series.title,
            m.Series.genres_json,
            m.Series.tvdb_id,
            m.Series.series_type,
            m.Series.poster_url,
        )
        .join(m.SonarrInstance)
        .where(m.Series.id != series.id, m.SonarrInstance.enabled.is_(True))
    )
    for row in s.execute(query):
        if series.tvdb_id and row.tvdb_id == series.tvdb_id:
            continue
        other = set(json.loads(row.genres_json or "[]"))
        common = genres & other
        if common:
            score = len(common) / len(genres | other)
            matches.append((score, row.series_type == series.series_type, row, sorted(common)))
    matches.sort(key=lambda item: (-item[0], not item[1], item[2].title.casefold(), item[2].id))
    seen = set()
    results = []
    for _, _, row, shared in matches:
        if row.tvdb_id and row.tvdb_id in seen:
            continue
        seen.add(row.tvdb_id)
        results.append(
            {
                "id": row.id,
                "title": row.title,
                "genres": shared,
                "poster_url": f"/api/v1/series/{row.id}/poster" if row.poster_url else None,
            }
        )
        if len(results) == 4:
            break
    return results


def timeline(s: Session, series: m.Series, specials: bool) -> list[dict[str, Any]]:
    detected = {}
    for event in s.scalars(
        select(m.Event)
        .where(
            m.Event.series_id == series.id,
            m.Event.type.in_(
                (
                    "episodes_available",
                    "finale_available",
                    "season_complete",
                    "part_complete",
                    "batch_complete",
                )
            ),
        )
        .order_by(m.Event.created_at)
    ):
        payload = json.loads(event.payload_json)
        for number in payload.get("episodes", []):
            detected[(payload.get("season"), number)] = _utc(event.created_at)
    watched = {}
    for play in s.scalars(
        select(m.WatchedEpisode)
        .where(m.WatchedEpisode.series_id == series.id, m.WatchedEpisode.watched_on.is_not(None))
        .order_by(m.WatchedEpisode.watched_on)
    ):
        if play.watched_on:
            watched[(play.season_number, play.episode_number)] = play.watched_on.isoformat()
    result = []
    for season in series.seasons:
        if not specials and season.number == 0:
            continue
        for episode in season.episodes:
            key = (season.number, episode.number)
            dates = {
                "air": _utc(episode.air_date_utc) if episode.air_date_utc else None,
                "import": _utc(episode.imported_at) if episode.imported_at else None,
                "reported": detected.get(key) if not episode.imported_at else None,
                "watched": watched.get(key),
            }
            for kind, at in dates.items():
                if at:
                    result.append({"season": key[0], "episode": key[1], "kind": kind, "at": at})
    return sorted(result, key=lambda e: e["at"], reverse=True)
