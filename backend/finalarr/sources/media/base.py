"""Shared types and HTTP handling for the media server clients."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol

import requests

TIMEOUT_SECONDS = 20
DEFAULT_PAGE_SIZE = 500


class MediaError(RuntimeError):
    pass


class IncompleteHistory(MediaError):
    def __init__(self) -> None:
        super().__init__("incomplete_watch_history")


@dataclass
class HistoryPages:
    """Count raw rows before filtering out movies, repeats or unmatched episodes."""

    limit: int
    start: int = 0
    total: int | None = None
    previous: list[dict[str, Any]] | None = None

    def complete(self, rows: list[dict[str, Any]], total: Any) -> bool:
        if total is not None:
            if not str(total).isdecimal():
                raise IncompleteHistory()
            count = int(total)
            if (self.total is not None and count != self.total) or (count == 0 and rows):
                raise IncompleteHistory()
            self.total = count
        if rows and rows == self.previous:
            raise IncompleteHistory()  # server ignored the offset
        self.previous = rows
        self.start += len(rows)
        if self.total is None:
            return len(rows) < self.limit
        if not rows and self.start < self.total:
            raise IncompleteHistory()
        return self.start >= self.total


@dataclass(frozen=True)
class MediaUserInfo:
    remote_id: str
    name: str


@dataclass(frozen=True)
class WatchedItem:
    series_tvdb: int | None  # None: the server knows no TVDB id, the series stays unmatched
    series_title: str
    season: int
    episode: int
    watched_on: date | None
    library_key: str | None = field(default=None, compare=False)


class MediaClient(Protocol):
    def __init__(self, url: str, token: str) -> None: ...

    def test(self) -> str: ...

    def users(self) -> list[MediaUserInfo]: ...

    def watched(self, user_id: str) -> list[WatchedItem]: ...


def get_json(
    http: requests.Session,
    name: str,
    url: str,
    headers: dict[str, str],
    params: dict[str, Any] | None = None,
) -> Any:
    """GET a JSON document; errors name the server, never the token."""
    try:
        response = http.get(
            url, params=params, headers=headers, timeout=TIMEOUT_SECONDS, allow_redirects=False
        )
    except requests.RequestException:
        raise MediaError(f"{name} cannot be reached") from None
    if response.status_code in (401, 403):
        raise MediaError(f"{name} rejected the token")
    if response.status_code != 200:
        raise MediaError(f"{name} answered HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError:
        raise MediaError(f"Unexpected response from {name}") from None


def send(
    http: requests.Session,
    name: str,
    method: str,
    url: str,
    headers: dict[str, str],
    params: dict[str, Any] | None = None,
) -> None:
    """POST/DELETE without a body we need back; errors name the server, never the token."""
    try:
        response = http.request(
            method,
            url,
            params=params,
            headers=headers,
            timeout=TIMEOUT_SECONDS,
            allow_redirects=False,
        )
    except requests.RequestException:
        raise MediaError(f"{name} cannot be reached") from None
    if response.status_code in (401, 403):
        raise MediaError(f"{name} rejected the token")
    if response.status_code not in (200, 204):
        raise MediaError(f"{name} answered HTTP {response.status_code}")


def tvdb_id(value: Any) -> int | None:
    text = str(value or "").strip()
    return int(text) if text.isdigit() else None
