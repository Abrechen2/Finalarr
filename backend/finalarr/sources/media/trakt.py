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


def _request(url: str, **kwargs: Any) -> requests.Response:
    try:
        response = requests.request(
            "POST" if "json" in kwargs else "GET", url, timeout=15, allow_redirects=False, **kwargs
        )
    except requests.RequestException:
        raise MediaError("Trakt unavailable") from None
    if response.status_code != 200:
        raise MediaError(f"Trakt HTTP {response.status_code}")
    return response


def oauth(route: str, **fields: str) -> dict[str, Any]:
    try:
        data = _request(AUTH + route, json=fields).json()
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
            "client_secret": fields["client_secret"],
            "access": data["access_token"],
            "refresh": data["refresh_token"],
            "expires": int(data.get("created_at", time.time())) + int(data["expires_in"]),
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        raise MediaError("Invalid Trakt authorization response") from None


class TraktAccount:
    def __init__(self, credentials: dict[str, Any], save: Callable[[str], None] | None = None):
        self.auth = credentials
        if save and credentials["expires"] < time.time() + 300:
            self.auth = oauth(
                "token",
                client_id=credentials["client_id"],
                client_secret=credentials["client_secret"],
                refresh_token=credentials["refresh"],
                grant_type="refresh_token",
                redirect_uri="urn:ietf:wg:oauth:2.0:oob",
            )
            save(json.dumps(self.auth))

    def _get(self, path: str, page: int | None = None) -> requests.Response:
        return _request(
            API + path,
            headers={
                "trakt-api-key": self.auth["client_id"],
                "trakt-api-version": "2",
                "Authorization": "Bearer " + self.auth["access"],
                "Content-Type": "application/json",
            },
            params={"page": page, "limit": 100} if page else {},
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

    def _items(self, path: str, paged: bool) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        page = 1
        while True:
            response = self._get(path, page if paged else None)
            rows = response.json()
            pages = int(response.headers.get("X-Pagination-Page-Count", 1))
            if (
                not isinstance(rows, list)
                or (pages > 1 and not rows)
                or int(response.headers.get("X-Pagination-Page", page)) != page
            ):
                raise ValueError
            result.extend(rows)
            if page >= pages:
                if len(result) != int(response.headers.get("X-Pagination-Item-Count", len(result))):
                    raise ValueError
                return result
            paged = True
            page += 1

    def watchlist(self) -> list[dict[str, Any]]:
        try:
            return [
                {
                    "title": item["show"]["title"],
                    "tvdb": item["show"]["ids"].get("tvdb"),
                    "trakt": int(item["show"]["ids"]["trakt"]),
                }
                for item in self._items("sync/watchlist/shows", True)
            ]
        except (ValueError, KeyError, TypeError, AttributeError):
            raise MediaError("Incomplete Trakt watchlist") from None

    def watched(self, remote_id: str) -> list[WatchedItem]:
        result = []
        try:
            for item in self._items("sync/watched/shows", False):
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
