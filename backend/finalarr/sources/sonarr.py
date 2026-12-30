"""Sonarr v3/v4 API client. Responses are validated at the boundary.

Following seasons needs three endpoints: system status, the series list and the
episodes of one series; the library check also reads the file lists. The only writes
are ``monitor_season`` and ``search_season`` (opt-in).

``hasFile`` on each episode is enough to know what is on disk. Only the
import date is retained from embedded file metadata.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, TypeVar
from urllib.parse import urlsplit

import requests
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

TIMEOUT_SECONDS = 10
# Sonarr walks the folder on disk before it answers; only the background check waits for it.
DISK_TIMEOUT_SECONDS = 60
RASTER_MAGIC = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/webp": (b"RIFF",),
    "image/gif": (b"GIF87a", b"GIF89a"),
}
_T = TypeVar("_T")


class SonarrError(RuntimeError):
    """Base class; messages are safe to show and never contain the API key."""


class SonarrUnreachable(SonarrError):
    pass


class SonarrAuthError(SonarrError):
    pass


class SonarrResponseError(SonarrError):
    pass


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True, frozen=True)


class SonarrImage(_Model):
    cover_type: str = Field(alias="coverType")
    remote_url: str | None = Field(default=None, alias="remoteUrl")


class SonarrSeason(_Model):
    season_number: int = Field(alias="seasonNumber")
    monitored: bool = True


class SonarrSeries(_Model):
    id: int
    title: str
    sort_title: str = Field(default="", alias="sortTitle")
    title_slug: str = Field(default="", alias="titleSlug")
    year: int | None = None
    tvdb_id: int | None = Field(default=None, alias="tvdbId")
    series_type: str = Field(default="standard", alias="seriesType")
    status: str = ""
    monitored: bool = True
    images: tuple[SonarrImage, ...] = ()
    seasons: tuple[SonarrSeason, ...] = ()
    tags: tuple[int, ...] = ()
    overview: str = ""
    network: str = ""
    runtime: int | None = None
    genres: tuple[str, ...] = ()

    @property
    def poster_url(self) -> str | None:
        return self._image("poster")

    @property
    def fanart_url(self) -> str | None:
        return self._image("fanart")

    def _image(self, cover_type: str) -> str | None:
        return next((i.remote_url for i in self.images if i.cover_type == cover_type), None)


class EpisodeFile(_Model):
    date_added: datetime | None = Field(default=None, alias="dateAdded")


class SonarrEpisode(_Model):
    id: int
    series_id: int = Field(alias="seriesId")
    season_number: int = Field(alias="seasonNumber")
    episode_number: int = Field(alias="episodeNumber")
    absolute_episode_number: int | None = Field(default=None, alias="absoluteEpisodeNumber")
    title: str = ""
    air_date_utc: datetime | None = Field(default=None, alias="airDateUtc")
    monitored: bool = True
    has_file: bool = Field(default=False, alias="hasFile")
    episode_file: EpisodeFile | None = Field(default=None, alias="episodeFile")
    finale_type: str | None = Field(default=None, alias="finaleType")
    overview: str = ""
    runtime: int | None = None


class SonarrTitle(_Model):
    title: str = ""


class LibrarySeries(SonarrSeries):
    """The series as the library check needs it; the sync does not keep these fields."""

    path: str
    alternate_titles: tuple[SonarrTitle, ...] = Field(default=(), alias="alternateTitles")


class DiskFile(_Model):
    path: str


class MediaInfo(_Model):
    run_time: str | None = Field(default=None, alias="runTime")


class TrackedEpisodeFile(_Model):
    path: str
    season_number: int = Field(alias="seasonNumber")
    media_info: MediaInfo | None = Field(default=None, alias="mediaInfo")


class RootFolder(_Model):
    class Folder(_Model):
        name: str
        path: str

    path: str
    accessible: bool = True
    unmapped_folders: tuple[Folder, ...] = Field(default=(), alias="unmappedFolders")


class SonarrTag(_Model):
    id: int
    label: str


class SonarrStatus(_Model):
    app_name: str = Field(default="", alias="appName")
    version: str = ""


def validate_base_url(url: str) -> str:
    """Accept only ``http(s)://host[:port][/path]`` without credentials."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("URL must start with http:// or https:// and name a host")
    if parts.username or parts.password:
        raise ValueError("URL must not contain credentials")
    return url.strip().rstrip("/")


class SonarrClient:
    app_name = "Sonarr"

    def __init__(
        self, base_url: str, api_key: str, session: requests.Session | None = None
    ) -> None:
        self._base = validate_base_url(base_url)
        self._key = api_key
        self._http = session or requests.Session()

    def system_status(self) -> SonarrStatus:
        return self._get("/api/v3/system/status", SonarrStatus)

    def series_list(self) -> list[SonarrSeries]:
        return self._get("/api/v3/series", list[SonarrSeries])

    def tags(self) -> dict[int, str]:
        return {t.id: t.label for t in self._get("/api/v3/tag", list[SonarrTag])}

    def series(self, series_id: int) -> SonarrSeries:
        return self._get(f"/api/v3/series/{series_id}", SonarrSeries)

    def episodes(self, series_id: int) -> list[SonarrEpisode]:
        return self._get(
            "/api/v3/episode",
            list[SonarrEpisode],
            {"seriesId": series_id, "includeEpisodeFile": "true"},
        )

    def library_series(self) -> list[LibrarySeries]:
        return self._get("/api/v3/series", list[LibrarySeries])

    def disk_files(self, path: str) -> list[DiskFile]:
        """Video files below ``path`` as Sonarr sees them, tracked or not."""
        return self._get(
            "/api/v3/filesystem/mediafiles",
            list[DiskFile],
            {"path": path},
            timeout=DISK_TIMEOUT_SECONDS,
        )

    def episode_files(self, series_id: int) -> list[TrackedEpisodeFile]:
        return self._get("/api/v3/episodefile", list[TrackedEpisodeFile], {"seriesId": series_id})

    def root_folders(self) -> list[RootFolder]:
        return self._get("/api/v3/rootfolder", list[RootFolder])

    def media_cover(self, series_id: int, name: str) -> tuple[bytes, str]:
        """An image Sonarr keeps for the series (e.g. ``poster-250.jpg``), with its type."""
        path = f"/api/v3/mediacover/{series_id}/{name}"
        response = self._request("GET", path)
        kind = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        # Raster images only, checked by their first bytes too: an SVG would run script
        # from Finalarr's own origin.
        magic = RASTER_MAGIC.get(kind)
        if magic is None or not any(response.content.startswith(m) for m in magic):
            raise SonarrResponseError(f"Unexpected response from {self.app_name} for {path}")
        return response.content, kind

    def monitor_season(self, series_id: int, season_number: int) -> None:
        """Monitor the series and this one season; the rest of Sonarr's series record
        (quality profile, path, other seasons) goes back unchanged."""
        path = f"/api/v3/series/{series_id}"
        body = self._request("GET", path).json()
        if not isinstance(body, dict) or not isinstance(body.get("seasons"), list):
            raise SonarrResponseError(f"Unexpected response from {self.app_name} for {path}")
        body["monitored"] = True
        for season in body["seasons"]:
            if season.get("seasonNumber") == season_number:
                season["monitored"] = True
        self._request("PUT", path, body, ok=(200, 202))

    def search_season(self, series_id: int, season_number: int) -> None:
        command = {"name": "SeasonSearch", "seriesId": series_id, "seasonNumber": season_number}
        self._request("POST", "/api/v3/command", command, ok=(200, 201))

    def _get(
        self,
        path: str,
        shape: type[_T],
        params: dict[str, Any] | None = None,
        timeout: int = TIMEOUT_SECONDS,
    ) -> _T:
        response = self._request("GET", path, params=params, timeout=timeout)
        try:
            return TypeAdapter(shape).validate_json(response.content)
        except ValidationError:
            raise SonarrResponseError(
                f"Unexpected response from {self.app_name} for {path}"
            ) from None

    def _request(
        self,
        method: str,
        path: str,
        body: Any = None,
        params: dict[str, Any] | None = None,
        ok: tuple[int, ...] = (200,),
        timeout: int = TIMEOUT_SECONDS,
    ) -> requests.Response:
        try:
            response = self._http.request(
                method,
                self._base + path,
                params=params,
                json=body,
                headers={"X-Api-Key": self._key, "Accept": "application/json"},
                timeout=timeout,
                allow_redirects=False,
            )
        except requests.Timeout:
            raise SonarrUnreachable(f"{self.app_name} did not answer within {timeout} s") from None
        except requests.RequestException:
            raise SonarrUnreachable(f"{self.app_name} cannot be reached") from None
        if response.status_code in (401, 403):
            raise SonarrAuthError(f"{self.app_name} rejected the API key")
        if response.is_redirect:
            raise SonarrResponseError(f"{self.app_name} answered with a redirect; check the URL")
        if response.status_code not in ok:
            raise SonarrResponseError(
                f"{self.app_name} answered HTTP {response.status_code} for {path}"
            )
        return response
