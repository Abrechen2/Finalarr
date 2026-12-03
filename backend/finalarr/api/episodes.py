"""Episode titles, texts and dates of one season, in the interface language."""

from __future__ import annotations

from flask import Blueprint, current_app, request
from flask.typing import ResponseReturnValue

from finalarr.api.clients import media_client, sonarr_client
from finalarr.api.common import ApiProblem, database, not_found
from finalarr.db.models import Season
from finalarr.services.episode_info import EpisodeSources, episode_info
from finalarr.services.source_catalog import disabled_sources

bp = Blueprint("episodes", __name__, url_prefix="/api/v1/seasons")


@bp.get("/<int:season_id>/episodes")
def season_episodes(season_id: int) -> ResponseReturnValue:
    language = request.args.get("lang", "de")
    if language not in ("de", "en"):
        raise ApiProblem(400, "bad_request", "lang must be de or en")
    extras = current_app.extensions["finalarr.extras"]
    with database().session() as s:
        season = s.get(Season, season_id)
        if season is None:
            raise not_found("Season")
        off = disabled_sources(s)
        sources = EpisodeSources(
            extras.cache,
            None if "tmdb" in off else extras.tmdb,
            sonarr_client,
            media_client,
        )
        return episode_info(s, season, language, sources)
