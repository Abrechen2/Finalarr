"""Read-only Trakt account. No account data goes through the metadata client."""

import json
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

import requests

from finalarr.sources.media.base import MediaError, MediaUserInfo, WatchedItem

AUTH = "https://auth.trakt.tv/oauth/"
API = "https://api.trakt.tv/"
# Trakt serves at most this many shows a page together with their episodes.
PAGE_SIZE = 100
OAUTH_ERRORS = {
    ("device/code", 401): "Trakt does not know this client ID",
    ("device/token", 410): "Trakt code expired, request a new one",
    ("device/token", 418): "Access was declined on Trakt",
    ("token", 400): "Trakt login expired, connect the account again",
}


class TraktHttpError(MediaError):
    def __init__(self, status: int, message: str | None = None) -> None:
        super().__init__(message or f"Trakt HTTP {status}")
        self.status = status


def _request(url: str, **kwargs: Any) -> requests.Response:
    try:
        response = requests.request(
            "POST" if "json" in kwargs else "GET", url, timeout=15, allow_redirects=False, **kwargs
        )
    except requests.RequestException:
        raise MediaError("Trakt unavailable") from None
    if response.status_code != 200:
        raise TraktHttpError(response.status_code)
    return response


def oauth(route: str, **fields: str) -> dict[str, Any]:
    """New Trakt apps have no client secret; an empty one is not sent."""
    try:
        data = _request(AUTH + route, json={k: v for k, v in fields.items() if v}).json()
        if route == "device/code":
            url = urlparse(data["verification_url"])
            if url.scheme != "https" or url.hostname not in (
                "trakt.tv",
                "auth.trakt.tv",
                "www.trakt.tv",
            ):
                raise ValueError
            return {
                "code": data["device_code"],
                "user_code": data["user_code"],
                "url": data["verification_url"],
                "interval": max(5, int(data["interval"])),
                "expires": time.time() + int(data["expires_in"]),
            }
        if not data["access_token"] or not data["refresh_token"]:
            raise ValueError
        return {
            "client_id": fields["client_id"],
            "client_secret": fields.get("client_secret", ""),
            "access": data["access_token"],
            "refresh": data["refresh_token"],
            "expires": int(data.get("created_at", time.time())) + int(data["expires_in"]),
        }
    except TraktHttpError as error:
        raise TraktHttpError(error.status, OAUTH_ERRORS.get((route, error.status))) from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise MediaError("Invalid Trakt authorization response") from None


class TraktAccount:
    def __init__(self, credentials: dict[str, Any], save: Callable[[str], None] | None = None):
        self.auth = credentials
        if save and credentials["expires"] < time.time() + 300:
            self.auth = oauth(
                "token",
                client_id=credentials["client_id"],
                client_secret=credentials.get("client_secret", ""),
                refresh_token=credentials["refresh"],
                grant_type="refresh_token",
                redirect_uri="urn:ietf:wg:oauth:2.0:oob",
            )
            save(json.dumps(self.auth))

    def _get(self, path: str, **params: str | int) -> requests.Response:
        return _request(
            API + path,
            headers={
                "trakt-api-key": self.auth["client_id"],
                "trakt-api-version": "2",
                "Authorization": "Bearer " + self.auth["access"],
                "Content-Type": "application/json",
            },
            params=params,
        )

    def test(self) -> str:
        return self.users()[0].name

    def users(self) -> list[MediaUserInfo]:
        try:
            user = self._get("users/me").json()
            identity = user["ids"].get("uuid") or user["ids"].get("trakt") or user["ids"]["slug"]
            if not identity or not user["username"]:
                raise ValueError
            return [MediaUserInfo(str(identity), user["username"])]
        except (ValueError, KeyError, TypeError, AttributeError):
            raise MediaError("Invalid Trakt profile") from None

    def _items(self, path: str, **params: str) -> list[dict[str, Any]]:
        """Every page, or an error: a partial list would delete watched marks."""
        result: list[dict[str, Any]] = []
        page = 1
        while True:
            response = self._get(path, page=page, limit=PAGE_SIZE, **params)
            rows = response.json()
            count = response.headers.get("X-Pagination-Page-Count")
            pages = int(count or 1)
            if (
                not isinstance(rows, list)
                or (count is None and len(rows) >= PAGE_SIZE)
                or (pages > 1 and not rows)
                or int(response.headers.get("X-Pagination-Page", page)) != page
            ):
                raise ValueError
            result.extend(rows)
            if page >= pages:
                if len(result) != int(response.headers.get("X-Pagination-Item-Count", len(result))):
                    raise ValueError
                return result
            page += 1

    def watchlist(self) -> list[dict[str, Any]]:
        try:
            return [
                {
                    "title": item["show"]["title"],
                    "tvdb": item["show"]["ids"].get("tvdb"),
                    "trakt": int(item["show"]["ids"]["trakt"]),
                }
                for item in self._items("sync/watchlist/shows")
            ]
        except (ValueError, KeyError, TypeError, AttributeError):
            raise MediaError("Incomplete Trakt watchlist") from None

    def watched(self, remote_id: str) -> list[WatchedItem]:
        result = []
        try:
            # Without extended=progress Trakt leaves the seasons out.
            for item in self._items("sync/watched/shows", extended="progress"):
                show = item["show"]
                for season in item["seasons"]:
                    for ep in season["episodes"]:
                        stamp = ep.get("last_watched_at")
                        result.append(
                            WatchedItem(
                                show["ids"].get("tvdb"),
                                show["title"],
                                int(season["number"]),
                                int(ep["number"]),
                                datetime.fromisoformat(stamp).date() if stamp else None,
                            )
                        )
            return result
        except (ValueError, KeyError, TypeError, AttributeError):
            raise MediaError("Incomplete Trakt history") from None
