"""Where the UI loads series images from: Finalarr itself (api/images.py), never TVDB."""

from __future__ import annotations

from finalarr.db.models import Series


def image_path(series: Series, kind: str) -> str | None:
    """What the UI gets instead of the TVDB address; None when Sonarr has no image."""
    remote = series.poster_url if kind == "poster" else series.fanart_url
    return f"/api/v1/series/{series.id}/{kind}" if remote else None
