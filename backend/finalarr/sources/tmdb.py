"""TMDB API (needs a free key): season list with air dates, often early."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

import requests

TMDB_URL = "https://api.themoviedb.org/3"
TIMEOUT_SECONDS = 10

SeasonRow = tuple[int, date | None, int | None]


# TMDB lists every way to subscribe ("… with Ads", "… Amazon Channel"); the user
# only needs the service itself.
_VARIANT = re.compile(
    r"\s+(standard with ads|with ads|amazon channel|apple tv channel|roku premium channel)$",
    re.IGNORECASE,
)
_ALIASES = {
    "paramount plus": "Paramount+",
    "anime digital network": "Animation Digital Network",
    "wow fiction": "WOW",
}


def main_providers(names: Iterable[str]) -> list[str]:
    """Collapse subscription variants into one entry per service, order kept."""
    found: dict[str, str] = {}
    for name in names:
        base = _VARIANT.sub("", name.strip())
        base = _ALIASES.get(base.lower(), base)
        found.setdefault(base.lower(), base)
    return list(found.values())


class TmdbError(RuntimeError):
    pass


@dataclass(frozen=True)
class TmdbExtras:
    trailer: str | None
    providers: tuple[str, ...]  # subscription services in the country
    link: str | None  # TMDB watch page (JustWatch data, needs attribution)


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


class TmdbClient:
    def __init__(self, api_key: str, session: requests.Session | None = None) -> None:
        self._key = api_key
        self._http = session or requests.Session()

    def tv_id_for_tvdb(self, tvdb_id: int) -> int | None:
        body = self._get(f"/find/{tvdb_id}", {"external_source": "tvdb_id"})
        results = body.get("tv_results") or []
        return int(results[0]["id"]) if results else None

    def seasons(self, tv_id: int) -> list[SeasonRow]:
        body = self._get(f"/tv/{tv_id}")
        return [
            (int(s["season_number"]), _date(s.get("air_date")), s.get("episode_count") or None)
            for s in body.get("seasons") or []
        ]

    def season_episodes(self, tv_id: int, season: int, language: str) -> list[dict[str, Any]]:
        """Titles and texts of one season in ``language`` ("de" or "en"). A name that is
        only TMDB's "Episode 3" placeholder, or no text, means it is not translated."""
        locale = {"de": "de-DE", "en": "en-US"}.get(language, language)
        body = self._get(f"/tv/{tv_id}/season/{season}", {"language": locale})
        rows = []
        for e in body.get("episodes") or []:
            name = str(e.get("name") or "").strip()
            if re.fullmatch(r"(Episode|Folge) \d+", name):
                name = ""
            rows.append(
                {
                    "number": int(e["episode_number"]),
                    "title": name,
                    "overview": str(e.get("overview") or "").strip(),
                    "runtime": e.get("runtime") or None,
                    "air_date": e.get("air_date") or None,
                }
            )
        return rows

    def extras(self, tv_id: int, country: str) -> TmdbExtras:
        body = self._get(f"/tv/{tv_id}", {"append_to_response": "videos,watch/providers"})
        videos = (body.get("videos") or {}).get("results") or []
        trailer = next(
            (
                v.get("key")
                for v in videos
                if v.get("site") == "YouTube" and v.get("type") == "Trailer" and v.get("key")
            ),
            None,
        )
        region = ((body.get("watch/providers") or {}).get("results") or {}).get(country) or {}
        providers = tuple(
            p["provider_name"] for p in region.get("flatrate") or [] if p.get("provider_name")
        )
        link = region.get("link")
        return TmdbExtras(
            trailer,
            providers,
            link if isinstance(link, str) and link.startswith("https://") else None,
        )

    def _get(self, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        query = dict(params or {})
        headers = {"Accept": "application/json"}
        if self._key.startswith("eyJ"):  # v4 read access token
            headers["Authorization"] = f"Bearer {self._key}"
        else:
            query["api_key"] = self._key
        try:
            response = self._http.get(
                TMDB_URL + path,
                params=query,
                headers=headers,
                timeout=TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except requests.RequestException:
            raise TmdbError("TMDB cannot be reached") from None
        if response.status_code != 200:
            raise TmdbError(f"TMDB answered HTTP {response.status_code}")
        try:
            body = response.json()
        except ValueError:
            raise TmdbError("Unexpected response from TMDB") from None
        if not isinstance(body, dict):
            raise TmdbError("Unexpected response from TMDB")
        return body
