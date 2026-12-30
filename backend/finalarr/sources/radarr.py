"""Radarr v3+ API client (read-only). Same transport, auth and error types as Sonarr;
only the movie list is needed, to see which collections are complete."""

from __future__ import annotations

from pydantic import Field

from finalarr.sources.sonarr import SonarrClient, _Model


class RadarrCollectionRef(_Model):
    title: str = ""
    tmdb_id: int | None = Field(default=None, alias="tmdbId")


class RadarrMovie(_Model):
    id: int
    title: str
    monitored: bool = True
    has_file: bool = Field(default=False, alias="hasFile")
    status: str = ""
    collection: RadarrCollectionRef | None = None


class RadarrClient(SonarrClient):
    app_name = "Radarr"

    def movies(self) -> list[RadarrMovie]:
        return self._get("/api/v3/movie", list[RadarrMovie])
