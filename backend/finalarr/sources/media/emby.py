"""Emby and Jellyfin (a fork of Emby): one client, two item routes."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

import requests

from finalarr.sources.media.base import (
    DEFAULT_PAGE_SIZE,
    HistoryPages,
    IncompleteHistory,
    MediaError,
    MediaUserInfo,
    WatchedItem,
    get_json,
    send,
    tvdb_id,
)
from finalarr.version import get_version

SERIES_BATCH = 50
MAX_EPISODES_PER_FILE = 2000
# Same order as services.watch_state: season 3 episode 12 → 300012.
EPISODE_ORDER = 100_000


def _played_on(user_data: dict[str, Any]) -> date | None:
    raw = str(user_data.get("LastPlayedDate") or "")
    try:
        return datetime.fromisoformat(raw[:19]).date() if raw else None
    except ValueError:
        return None


class EmbyClient:
    name = "Emby"

    def __init__(
        self,
        url: str,
        token: str,
        session: requests.Session | None = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> None:
        self._url = url.rstrip("/")
        self._headers = {**self._auth(token), "Accept": "application/json"}
        self._http = session or requests.Session()
        self._page = page_size

    def _auth(self, token: str) -> dict[str, str]:
        return {"X-Emby-Token": token}

    def _items_route(self, user_id: str) -> tuple[str, dict[str, str]]:
        return f"/Users/{user_id}/Items", {}

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return get_json(self._http, self.name, self._url + path, self._headers, params)

    def test(self) -> str:
        info = self._get("/System/Info")
        if not isinstance(info, dict):
            raise MediaError(f"Unexpected response from {self.name}")
        return f"{info.get('ServerName', self.name)} {info.get('Version', '')}".strip()

    def users(self) -> list[MediaUserInfo]:
        rows = self._get("/Users")
        if not isinstance(rows, list):
            raise MediaError(f"Unexpected response from {self.name}")
        return [
            MediaUserInfo(str(r["Id"]), str(r.get("Name") or r["Id"])) for r in rows if r.get("Id")
        ]

    def watched(self, user_id: str) -> list[WatchedItem]:
        path, extra = self._items_route(user_id)
        episodes: list[dict[str, Any]] = []
        pages = HistoryPages(self._page)
        while True:
            page = self._get(
                path,
                {
                    **extra,
                    "Recursive": "true",
                    "IncludeItemTypes": "Episode",
                    "IsPlayed": "true",
                    "Fields": "ProviderIds",
                    "EnableImages": "false",
                    "StartIndex": pages.start,
                    "Limit": self._page,
                },
            )
            rows = page.get("Items") if isinstance(page, dict) else None
            if not isinstance(rows, list):
                raise IncompleteHistory()
            episodes += rows
            if pages.complete(rows, page.get("TotalRecordCount")):
                break
        series_ids = sorted({str(e["SeriesId"]) for e in episodes if e.get("SeriesId")})
        tvdb = self._series_tvdb(path, extra, series_ids)
        return [
            WatchedItem(
                library_key=str(e["SeriesId"]) if e.get("SeriesId") else None,
                series_tvdb=tvdb.get(str(e.get("SeriesId"))),
                series_title=str(e.get("SeriesName") or ""),
                season=int(e["ParentIndexNumber"]),
                episode=int(e["IndexNumber"]),
                watched_on=_played_on(e.get("UserData") or {}),
            )
            for e in episodes
            if isinstance(e.get("ParentIndexNumber"), int) and isinstance(e.get("IndexNumber"), int)
        ]

    def available_episodes(self, user_id: str, series_tvdb: int) -> set[tuple[int, int]]:
        """Indexed episodes, including files spanning several episode numbers."""
        path, extra = self._items_route(user_id)
        available: set[tuple[int, int]] = set()
        for series_id in self._series_ids(path, extra, series_tvdb):
            available.update(self._available_in_library(path, extra, series_id))
        return available

    def _available_in_library(
        self, path: str, extra: dict[str, str], series_id: str
    ) -> Iterator[tuple[int, int]]:
        params = {**extra, "ParentId": series_id, "IncludeItemTypes": "Episode", "Fields": "Path"}
        for row in self._pages(path, params):
            location = row.get("LocationType")
            if (
                str(row.get("SeriesId", series_id)) != series_id
                or location not in (None, "FileSystem")
                or (location is None and not row.get("Path"))
                or row.get("IsMissing")
                or row.get("IsPlaceHolder")
            ):
                continue
            season, first = row.get("ParentIndexNumber"), row.get("IndexNumber")
            if type(season) is not int or type(first) is not int:
                continue
            last = row.get("IndexNumberEnd")
            if type(last) is not int or not first <= last < first + MAX_EPISODES_PER_FILE:
                last = first
            for number in range(first, last + 1):
                yield season, number

    def set_played(
        self, user_id: str, series_tvdb: int, marks: list[tuple[int, int, bool]]
    ) -> list[tuple[int, int]]:
        """Mark episodes (season, episode, played) for one user; returns the ones this
        server does not have."""
        path, extra = self._items_route(user_id)
        series_id = self._find_series(path, extra, series_tvdb)
        if series_id is None:
            return [(season, episode) for season, episode, _ in marks]
        ids = {
            (e["ParentIndexNumber"], e["IndexNumber"]): str(e["Id"])
            for e in self._episodes(path, extra, series_id)
            if isinstance(e.get("ParentIndexNumber"), int) and isinstance(e.get("IndexNumber"), int)
        }
        missing = []
        for season, episode, played in marks:
            item = ids.get((season, episode))
            if item is None:
                missing.append((season, episode))
                continue
            route, params = self._played_route(user_id, item)
            send(
                self._http,
                self.name,
                "POST" if played else "DELETE",
                self._url + route,
                self._headers,
                params,
            )
        return missing

    def set_played_through(self, user_id: str, series_tvdb: int, position: int) -> bool:
        """Mark every regular episode the server has up to ``position`` (season * 100000 +
        episode) as played for one user; False when the server lacks the series."""
        path, extra = self._items_route(user_id)
        series_id = self._find_series(path, extra, series_tvdb)
        if series_id is None:
            return False
        for e in self._episodes(path, extra, series_id):
            season, number = e.get("ParentIndexNumber"), e.get("IndexNumber")
            if not isinstance(season, int) or not isinstance(number, int) or season < 1:
                continue
            if season * EPISODE_ORDER + number > position or (e.get("UserData") or {}).get(
                "Played"
            ):
                continue
            route, params = self._played_route(user_id, str(e["Id"]))
            send(self._http, self.name, "POST", self._url + route, self._headers, params)
        return True

    def _episodes(self, path: str, extra: dict[str, str], series_id: str) -> list[dict[str, Any]]:
        return self._pages(path, {**extra, "ParentId": series_id, "IncludeItemTypes": "Episode"})

    def episode_texts(self, user_id: str, series_tvdb: int) -> list[dict[str, Any]]:
        """Names and texts the server holds for a series' episodes (its NFO files or
        online metadata, in the server's language); empty when it lacks the series."""
        path, extra = self._items_route(user_id)
        series_id = self._find_series(path, extra, series_tvdb)
        if series_id is None:
            return []
        rows = self._pages(
            path,
            {
                **extra,
                "ParentId": series_id,
                "IncludeItemTypes": "Episode",
                "Fields": "Overview,RunTimeTicks",
            },
        )
        return [
            {
                "season": e["ParentIndexNumber"],
                "number": e["IndexNumber"],
                "title": str(e.get("Name") or "").strip(),
                "overview": str(e.get("Overview") or "").strip(),
                "runtime": round(int(e["RunTimeTicks"]) / 600_000_000)
                if e.get("RunTimeTicks")
                else None,
            }
            for e in rows
            if isinstance(e.get("ParentIndexNumber"), int) and isinstance(e.get("IndexNumber"), int)
        ]

    def _played_route(self, user_id: str, item_id: str) -> tuple[str, dict[str, str]]:
        return f"/Users/{user_id}/PlayedItems/{item_id}", {}

    def _find_series(self, path: str, extra: dict[str, str], tvdb: int) -> str | None:
        return next(self._series_ids(path, extra, tvdb), None)

    def _series_ids(self, path: str, extra: dict[str, str], tvdb: int) -> Iterator[str]:
        for row in self._pages(
            path, {**extra, "IncludeItemTypes": "Series", "Fields": "ProviderIds"}
        ):
            raw = row.get("ProviderIds", {})
            if not isinstance(raw, dict):
                raise MediaError(f"Unexpected response from {self.name}")
            providers = {k.lower(): v for k, v in raw.items()}
            if tvdb_id(providers.get("tvdb")) == tvdb:
                if not row.get("Id"):
                    raise MediaError(f"Unexpected response from {self.name}")
                yield str(row["Id"])

    def _pages(self, path: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        pages = HistoryPages(self._page)
        while True:
            page = self._get(
                path,
                {
                    **params,
                    "Recursive": "true",
                    "EnableImages": "false",
                    "StartIndex": len(rows),
                    "Limit": self._page,
                },
            )
            items = page.get("Items") if isinstance(page, dict) else None
            if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
                raise MediaError(f"Unexpected response from {self.name}")
            rows += items
            if pages.complete(items, page.get("TotalRecordCount")):
                return rows

    def _series_tvdb(
        self, path: str, extra: dict[str, str], series_ids: list[str]
    ) -> dict[str, int | None]:
        found: dict[str, int | None] = {}
        for i in range(0, len(series_ids), SERIES_BATCH):
            chunk = series_ids[i : i + SERIES_BATCH]
            page = self._get(path, {**extra, "Ids": ",".join(chunk), "Fields": "ProviderIds"})
            for row in page.get("Items", []) if isinstance(page, dict) else []:
                providers = {k.lower(): v for k, v in (row.get("ProviderIds") or {}).items()}
                found[str(row.get("Id"))] = tvdb_id(providers.get("tvdb"))
        return found


class JellyfinClient(EmbyClient):
    name = "Jellyfin"

    def _auth(self, token: str) -> dict[str, str]:
        # Jellyfin 12 accepts the key only in this header (no X-Emby-Token, no ?api_key);
        # older versions take it as well.
        return {
            "Authorization": (
                'MediaBrowser Client="Finalarr", Device="Finalarr", DeviceId="finalarr", '
                f'Version="{get_version()}", Token="{token}"'
            )
        }

    def _items_route(self, user_id: str) -> tuple[str, dict[str, str]]:
        # /Users/{id}/Items is deprecated since Jellyfin 10.9.
        return "/Items", {"userId": user_id}

    def _played_route(self, user_id: str, item_id: str) -> tuple[str, dict[str, str]]:
        return f"/UserPlayedItems/{item_id}", {"userId": user_id}
